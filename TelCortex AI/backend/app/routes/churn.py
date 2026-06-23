"""
Churn Intelligence API — /api/churn/*

Endpoints:
    GET  /api/churn/health                      — model health + scoring stats
    GET  /api/churn/subscribers                 — filtered, sorted, paginated list
    GET  /api/churn/subscribers/<id>/explain    — full structured SHAP breakdown
    GET  /api/churn/model/metrics               — evaluation metrics (latest or versioned)
    POST /api/churn/retrain                     — admin-only: trigger retrain + re-score

Query parameters for GET /api/churn/subscribers:
    operator_id      — from tenant header/query (auto-resolved)
    threshold        — float 0.0–1.0, min churn_probability (default 0.0)
    risk_tier        — filter: "low" | "medium" | "high" | "critical"
    retention_action — filter: "monitor" | "offer_discount" | "priority_support" | …
    model_version    — filter: specific model version string
    sort_by          — "churn_probability" (default) | "scored_at" | "risk_tier"
    sort_order       — "desc" (default) | "asc"
    page             — int (default 1)
    per_page         — int (default 50, max 200)
"""
from __future__ import annotations

import logging
import threading
import time

from flask import Blueprint, jsonify, request

from app.utils.auth_decorators import role_required
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

churn_bp = Blueprint("churn", __name__)

# Valid sort columns for GET /subscribers
_SORTABLE_COLS = frozenset({"churn_probability", "scored_at", "risk_tier"})

# Numeric risk-tier sort weight used in ORDER BY
_TIER_WEIGHTS = {"critical": 4, "high": 3, "medium": 2, "low": 1}


# ------------------------------------------------------------------ #
# Internal helpers                                                     #
# ------------------------------------------------------------------ #

def _parse_int(val, default: int) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _parse_float(val, default: float) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ #
# GET /api/churn/health                                                #
# ------------------------------------------------------------------ #

@churn_bp.route("/health", methods=["GET"])
def health():
    """
    Model health and scoring summary.

    Returns:
        model_loaded             — True if a model is in memory
        version                  — current model version string (or null)
        accuracy                 — hold-out accuracy of loaded model (or null)
        roc_auc                  — hold-out ROC-AUC (or null)
        optimal_threshold        — F1-maximising threshold (or null)
        training_date            — ISO-8601 UTC timestamp of last training run
        total_scored_subscribers — number of scored subscribers for this operator
        available_versions       — list of all persisted model versions
        total_versions           — count of persisted models
    """
    from app.services.churn_scoring_service import _get_cached_model
    from app.ml import churn_model_registry as registry
    from app.models.churn_ml_models import SubscriberChurnScore

    operator_id = get_operator_id()
    model, version = _get_cached_model()

    accuracy = None
    roc_auc = None
    optimal_threshold = None
    training_date = None

    if version:
        meta = registry.get_model_metadata(version)
        metrics_section = meta.get("metrics", {})
        accuracy = metrics_section.get("accuracy")
        roc_auc = metrics_section.get("roc_auc")
        optimal_threshold = meta.get("optimal_threshold")
        training_date = meta.get("trained_at")

    total_scored = (
        SubscriberChurnScore.query
        .filter_by(operator_id=operator_id)
        .count()
    )
    available_versions = registry.list_versions()

    logger.info(
        "[HEALTH] operator=%s model_loaded=%s version=%s total_scored=%d",
        operator_id, model is not None, version or "none", total_scored,
    )

    return jsonify({
        "status": "success",
        "data": {
            "model_loaded": model is not None,
            "version": version,
            "accuracy": round(accuracy, 4) if accuracy is not None else None,
            "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
            "optimal_threshold": (
                round(optimal_threshold, 4) if optimal_threshold is not None else None
            ),
            "training_date": training_date,
            "total_scored_subscribers": total_scored,
            "available_versions": available_versions,
            "total_versions": len(available_versions),
        },
    })


# ------------------------------------------------------------------ #
# GET /api/churn/subscribers                                           #
# ------------------------------------------------------------------ #

@churn_bp.route("/subscribers", methods=["GET"])
def get_churn_subscribers():
    """
    Return filtered, sorted, paginated churn subscriber scores.

    Supports filtering by risk_tier, retention_action, model_version, and a
    minimum churn_probability threshold. Sorting by churn_probability (default),
    scored_at, or risk_tier. Model version is included in every item.
    """
    from app.models.churn_ml_models import SubscriberChurnScore
    from sqlalchemy import case, asc, desc

    operator_id = get_operator_id()

    # ── Query parameters ─────────────────────────────────────────────── #
    threshold = max(0.0, min(1.0, _parse_float(
        request.args.get("threshold", "0.0"), 0.0
    )))
    risk_tier = request.args.get("risk_tier", "").strip().lower() or None
    retention_action = request.args.get("retention_action", "").strip() or None
    model_version = request.args.get("model_version", "").strip() or None
    sort_by = request.args.get("sort_by", "churn_probability").strip()
    sort_order = request.args.get("sort_order", "desc").strip().lower()
    page = max(1, _parse_int(request.args.get("page", "1"), 1))
    per_page = min(200, max(1, _parse_int(request.args.get("per_page", "50"), 50)))

    if sort_by not in _SORTABLE_COLS:
        sort_by = "churn_probability"
    if sort_order not in ("asc", "desc"):
        sort_order = "desc"

    # ── Build query ───────────────────────────────────────────────────── #
    q = SubscriberChurnScore.query.filter(
        SubscriberChurnScore.operator_id == operator_id,
        SubscriberChurnScore.churn_probability >= threshold,
    )

    if risk_tier:
        q = q.filter(SubscriberChurnScore.risk_tier == risk_tier)
    if retention_action:
        q = q.filter(SubscriberChurnScore.retention_action == retention_action)
    if model_version:
        q = q.filter(SubscriberChurnScore.model_version == model_version)

    # ── Sorting ───────────────────────────────────────────────────────── #
    order_fn = desc if sort_order == "desc" else asc

    if sort_by == "risk_tier":
        # Map tier strings to numeric weights for correct ordering
        sort_col = case(
            (SubscriberChurnScore.risk_tier == "critical", 4),
            (SubscriberChurnScore.risk_tier == "high", 3),
            (SubscriberChurnScore.risk_tier == "medium", 2),
            (SubscriberChurnScore.risk_tier == "low", 1),
            else_=0,
        )
    else:
        sort_col = getattr(SubscriberChurnScore, sort_by)

    q = q.order_by(order_fn(sort_col))

    # ── Paginate ──────────────────────────────────────────────────────── #
    total = q.count()
    items = q.offset((page - 1) * per_page).limit(per_page).all()
    pages = (total + per_page - 1) // per_page if per_page > 0 else 0

    logger.info(
        "[SUBSCRIBERS] operator=%s threshold=%.2f tier=%s action=%s "
        "version=%s sort=%s.%s page=%d/%d total=%d",
        operator_id, threshold,
        risk_tier or "*", retention_action or "*",
        model_version or "*", sort_by, sort_order,
        page, pages, total,
    )

    return jsonify({
        "status": "success",
        "data": {
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": pages,
            "filters": {
                "threshold": threshold,
                "risk_tier": risk_tier,
                "retention_action": retention_action,
                "model_version": model_version,
                "sort_by": sort_by,
                "sort_order": sort_order,
            },
            "items": [s.to_dict() for s in items],
        },
    })


# ------------------------------------------------------------------ #
# GET /api/churn/subscribers/<subscriber_id>/explain                   #
# ------------------------------------------------------------------ #

@churn_bp.route("/subscribers/<subscriber_id>/explain", methods=["GET"])
def explain_subscriber(subscriber_id: str):
    """
    Return a full structured SHAP explanation for one subscriber.

    SHAP values are re-computed from the stored feature_snapshot so the
    explanation is always consistent with the scored values.

    Query params:
        top_n    — number of top drivers to return per direction (default 5, max 23)

    Response includes:
        explanation.prediction       — stored churn probability
        explanation.risk_tier        — stored risk tier
        explanation.top_drivers      — top N by absolute impact
        explanation.positive_drivers — features increasing churn risk
        explanation.negative_drivers — features decreasing churn risk
        explanation.confidence       — fraction of total SHAP covered by top N
        explanation.method           — "shap" | "fallback" | "stored"
        all_shap_drivers             — full 23-feature ranked attribution
        feature_snapshot             — raw feature values at scoring time
        model_version                — model that produced this score
    """
    import numpy as np
    from app.models.churn_ml_models import SubscriberChurnScore
    from app.ml.churn_explainer import ChurnExplainer
    from app.ml.churn_features import FEATURE_NAMES
    from app.services.churn_scoring_service import _get_cached_model

    operator_id = get_operator_id()
    top_n = min(
        len(FEATURE_NAMES),
        max(1, _parse_int(request.args.get("top_n", "5"), 5)),
    )

    score_row = SubscriberChurnScore.query.filter_by(
        subscriber_id=subscriber_id, operator_id=operator_id
    ).first()

    if not score_row:
        logger.info(
            "[EXPLAIN] subscriber=%s operator=%s — not found",
            subscriber_id, operator_id,
        )
        return jsonify({
            "status": "not_found",
            "message": f"No churn score found for subscriber {subscriber_id}. "
                       "Run POST /api/churn/retrain to score subscribers.",
        }), 404

    detail = score_row.to_detail_dict()
    detail["model_version"] = score_row.model_version

    # Default explanation from stored drivers (fallback if re-compute fails)
    explanation: dict = {
        "prediction": round(score_row.churn_probability, 4),
        "risk_tier": score_row.risk_tier,
        "top_drivers": score_row.shap_top_drivers or [],
        "positive_drivers": [],
        "negative_drivers": [],
        "confidence": 0.0,
        "method": "stored",
    }
    all_shap_drivers: list = score_row.shap_top_drivers or []

    snapshot = score_row.feature_snapshot or {}
    model, _ = _get_cached_model()

    if model and snapshot:
        try:
            feat_vec = np.array(
                [snapshot.get(name, 0.0) for name in FEATURE_NAMES],
                dtype=np.float32,
            )
            explainer = ChurnExplainer(model.get_booster(), FEATURE_NAMES)

            # Rich structured explanation
            explanation = explainer.explain_full(
                feat_vec,
                prediction=score_row.churn_probability,
                risk_tier=score_row.risk_tier,
                top_n=top_n,
            )

            # Full 23-feature ranked attribution for comprehensive view
            all_shap_drivers = explainer.explain(feat_vec, top_n=len(FEATURE_NAMES))

            logger.info(
                "[EXPLAIN] subscriber=%s method=%s confidence=%.4f "
                "top_driver=%s pos=%d neg=%d",
                subscriber_id,
                explanation.get("method"),
                explanation.get("confidence", 0.0),
                (explanation.get("top_drivers") or [{}])[0].get("feature", "none"),
                len(explanation.get("positive_drivers", [])),
                len(explanation.get("negative_drivers", [])),
            )
        except Exception:
            logger.exception(
                "[EXPLAIN] re-explain failed for subscriber=%s — using stored drivers",
                subscriber_id,
            )
            explanation["method"] = "stored_fallback"
    else:
        reason = "no model loaded" if not model else "no feature snapshot"
        logger.info(
            "[EXPLAIN] subscriber=%s — using stored drivers (%s)",
            subscriber_id, reason,
        )

    detail["explanation"] = explanation
    detail["all_shap_drivers"] = all_shap_drivers

    return jsonify({"status": "success", "data": detail})


# ------------------------------------------------------------------ #
# GET /api/churn/model/metrics                                         #
# ------------------------------------------------------------------ #

@churn_bp.route("/model/metrics", methods=["GET"])
def get_model_metrics():
    """
    Return model evaluation metrics and registry metadata.

    Query params:
        version   — specific model version (optional; defaults to latest)
        list_all  — "true" to list metrics for all versions (default false)

    Response (single version) includes:
        Core metrics: accuracy, precision, recall, f1, roc_auc
        CV metrics:   cv_roc_auc_mean/std, cv_f1_mean/std
        Threshold:    optimal_threshold
        Reports:      confusion_matrix, classification_report, feature_importances
        Metadata:     registry_metadata (full sidecar JSON for that version)
    """
    from app.services.churn_scoring_service import get_model_metrics as _get_metrics
    from app.ml import churn_model_registry as registry

    version = request.args.get("version", "").strip() or None
    list_all = request.args.get("list_all", "false").strip().lower() == "true"

    if list_all:
        versions = registry.list_versions()
        metrics_list = []
        for v in reversed(versions):  # newest first
            m = _get_metrics(version=v)
            if m:
                meta = registry.get_model_metadata(v)
                metrics_list.append({
                    **m,
                    "registry_metadata": meta,
                })
        logger.info(
            "[METRICS] list_all=true — returning %d versions", len(metrics_list)
        )
        return jsonify({
            "status": "success",
            "data": {
                "total_versions": len(versions),
                "versions": versions,
                "metrics": metrics_list,
            },
        })

    metrics = _get_metrics(version=version)
    if not metrics:
        return jsonify({
            "status": "not_found",
            "message": (
                "No trained model found. POST /api/churn/retrain to train one."
            ),
        }), 404

    resolved_version = metrics.get("model_version")
    meta = registry.get_model_metadata(resolved_version)

    logger.info(
        "[METRICS] version=%s accuracy=%.4f roc_auc=%.4f cv_auc=%.4f±%.4f",
        resolved_version,
        metrics.get("accuracy") or 0,
        metrics.get("roc_auc") or 0,
        metrics.get("cv_roc_auc_mean") or 0,
        metrics.get("cv_roc_auc_std") or 0,
    )

    return jsonify({
        "status": "success",
        "data": {
            **metrics,
            "registry_metadata": meta,
        },
    })


# ------------------------------------------------------------------ #
# POST /api/churn/retrain                                              #
# ------------------------------------------------------------------ #

@churn_bp.route("/retrain", methods=["POST"])
@role_required("admin")
def retrain_model():
    """
    Trigger model retrain + full subscriber scoring in a background thread.
    Returns immediately with a job acknowledgement.

    Body (JSON, optional):
        algorithm — "xgboost" | "lightgbm" | "random_forest" (default: xgboost)
    """
    from app.services import churn_scoring_service
    from flask import current_app

    from app.extensions import db
    from app.models.subscriber_profile import SubscriberProfile
    from sqlalchemy import func

    body = request.get_json(silent=True) or {}
    algorithm = body.get("algorithm", "xgboost")
    operator_id = get_operator_id()
    app = current_app._get_current_object()

    # Pre-flight: ensure there is subscriber data to train on.
    # • "All Operators" (operator_id=None): auto-pick the operator with the most
    #   profiles so the user doesn't have to select one manually.
    # • Specific operator: verify it actually has profiles.
    # In both cases, fail synchronously with a 400 so the UI can surface a
    # helpful message instead of silently aborting in the background thread.
    if operator_id is None:
        best = (
            db.session.query(
                SubscriberProfile.operator_id,
                func.count().label("cnt"),
            )
            .group_by(SubscriberProfile.operator_id)
            .order_by(func.count().desc())
            .first()
        )
        if best and best.cnt >= 1:
            operator_id = best.operator_id
            logger.info(
                "[RETRAIN] All-operators mode: auto-selected operator=%s (%d subscribers)",
                operator_id, best.cnt,
            )
        else:
            return jsonify({
                "status": "error",
                "message": (
                    "No subscriber data found. "
                    "Please generate Demo Data or upload a CSV first, then retrain."
                ),
            }), 400
    else:
        count = SubscriberProfile.query.filter_by(operator_id=operator_id).count()
        if count == 0:
            return jsonify({
                "status": "error",
                "message": (
                    f"No subscriber data found for operator '{operator_id}'. "
                    "Please generate Demo Data or upload a CSV first, then retrain."
                ),
            }), 400

    def _run():
        import json as _j
        t0 = time.time()
        thread_name = threading.current_thread().name
        logger.info(
            "[RETRAIN] thread=%s operator=%s algorithm=%s — job started",
            thread_name, operator_id, algorithm,
        )
        # #region agent log
        try:
            with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(t0 * 1000), "loc": "churn.py:_run:start", "hyp": "H-A", "runId": "run1", "msg": "thread started", "data": {"operator_id": operator_id, "algorithm": algorithm, "thread": thread_name}}) + "\n")
        except Exception:
            pass
        # #endregion
        try:
            with app.app_context():
                try:
                    summary = churn_scoring_service.retrain_model(
                        operator_id, algorithm=algorithm
                    )
                    elapsed = time.time() - t0
                    # #region agent log
                    try:
                        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn.py:_run:summary", "hyp": "H-B", "runId": "run1", "msg": "retrain_model returned", "data": {"summary_keys": list(summary.keys()) if summary else None, "has_error": bool(summary.get("error")), "error": summary.get("error"), "version": summary.get("version"), "samples": summary.get("samples"), "elapsed": round(elapsed, 2)}}) + "\n")
                    except Exception:
                        pass
                    # #endregion
                    if summary.get("error"):
                        logger.error(
                            "[RETRAIN] thread=%s FAILED in retrain_model: %s (%.1fs)",
                            thread_name, summary["error"], elapsed,
                        )
                    else:
                        logger.info(
                            "[RETRAIN] thread=%s retrain_model OK — version=%s AUC=%.3f "
                            "samples=%d churn_rate=%.1f%% (%.1fs)",
                            thread_name,
                            summary.get("version"),
                            summary.get("metrics", {}).get("roc_auc", 0),
                            summary.get("samples", 0),
                            100 * summary.get("churn_rate", 0),
                            elapsed,
                        )
                        churn_scoring_service.score_all_subscribers(operator_id)
                        logger.info(
                            "[RETRAIN] thread=%s score_all_subscribers complete "
                            "(total_elapsed=%.1fs)",
                            thread_name, time.time() - t0,
                        )
                except Exception:
                    logger.exception(
                        "[RETRAIN] thread=%s UNHANDLED EXCEPTION after %.1fs",
                        thread_name, time.time() - t0,
                    )
                    # #region agent log
                    import traceback as _tb
                    try:
                        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn.py:_run:inner_except", "hyp": "H-A", "runId": "run1", "msg": "INNER EXCEPTION caught", "data": {"traceback": _tb.format_exc()[-800:]}}) + "\n")
                    except Exception:
                        pass
                    # #endregion
        except Exception:
            logger.exception(
                "[RETRAIN] thread=%s OUTER EXCEPTION (app_context failure) after %.1fs",
                thread_name, time.time() - t0,
            )
            # #region agent log
            import traceback as _tb
            try:
                with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                    _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn.py:_run:outer_except", "hyp": "H-A", "runId": "run1", "msg": "OUTER EXCEPTION (app_context)", "data": {"traceback": _tb.format_exc()[-800:]}}) + "\n")
            except Exception:
                pass
            # #endregion

    t = threading.Thread(target=_run, daemon=True)
    t.start()

    return jsonify({
        "status": "accepted",
        "message": (
            f"Churn model retrain started in background (algorithm={algorithm})"
        ),
        "operator_id": operator_id,
    }), 202


# ------------------------------------------------------------------ #
# GET /api/churn/outlook                                               #
# ------------------------------------------------------------------ #

@churn_bp.route("/outlook", methods=["GET"])
def churn_outlook():
    """
    Aggregate churn KPIs from existing subscriber_churn_scores.

    Returns:
        total_subscribers        — all scored subscribers for this operator
        high_risk_subscribers    — count with risk_tier in ('high', 'critical')
        expected_churners_30d    — sum of all churn_probability values (rounded)
        revenue_at_risk          — sum of avg_billing_amount*30 for high-risk rows
        top_churn_drivers        — [{feature, impact_pct}] ranked by SHAP magnitude
        recommended_focus        — human-readable action area derived from top driver
    """
    from app.services.churn_outlook_service import get_churn_outlook

    operator_id = get_operator_id()
    result = get_churn_outlook(operator_id)
    return jsonify({"status": "ok", "data": result}), 200


# ------------------------------------------------------------------ #
# GET /api/churn/outlook/customers                                     #
# ------------------------------------------------------------------ #

@churn_bp.route("/outlook/customers", methods=["GET"])
def churn_outlook_customers():
    """
    Return high-risk subscribers sorted by churn_probability descending.

    Query parameters:
        limit  — max rows to return (default 100, max 500)

    Each item: subscriber_id, churn_probability, risk_tier,
               retention_action, top_shap_driver
    """
    from app.services.churn_outlook_service import get_high_risk_customers

    operator_id = get_operator_id()
    limit = _parse_int(request.args.get("limit"), 100)
    items = get_high_risk_customers(operator_id, limit=limit)
    return jsonify({"status": "ok", "data": items}), 200


# ------------------------------------------------------------------ #
# GET /api/churn/intelligence                                         #
# ------------------------------------------------------------------ #

@churn_bp.route("/intelligence", methods=["GET"])
def churn_intelligence():
    """
    AI Churn Intelligence — aggregate churn findings plus an LLM-generated
    (Ollama / Qwen3:8B) executive narrative.

    Query parameters:
        refresh — "true" to bypass the narrative cache and regenerate

    Returns:
        total_customers, predicted_churners, expected_churners_30d,
        revenue_at_risk(+formatted), estimated_revenue_saved(+formatted),
        churn_distribution, top_churn_drivers, high_risk_customers,
        ai { executive_summary, customers_at_risk, top_churn_reasons,
             revenue_at_risk, recommended_actions, retention_strategy, engine }
    """
    from app.services.churn_intelligence_service import get_churn_intelligence

    operator_id = get_operator_id() or "default"
    force_refresh = request.args.get("refresh", "false").strip().lower() == "true"
    wait_for_ai = request.args.get("wait", "false").strip().lower() == "true"

    try:
        result = get_churn_intelligence(
            operator_id, force_refresh=force_refresh, wait_for_ai=wait_for_ai
        )
        return jsonify({"status": "ok", "data": result}), 200
    except Exception:
        logger.exception(
            "[CHURN_AI] intelligence failed for operator=%s", operator_id
        )
        return jsonify({
            "status": "error",
            "message": "Failed to generate churn intelligence.",
        }), 500
