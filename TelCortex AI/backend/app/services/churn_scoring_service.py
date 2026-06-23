"""
churn_scoring_service — orchestrates training, scoring, and querying
of the ML-based churn prediction layer.

Public API:
    retrain_model(operator_id, algorithm)  — simulate labels → train → persist
    score_all_subscribers(operator_id)     — score + SHAP for all subscribers
    score_single_subscriber(subscriber_id, operator_id) → (prob, tier, drivers)
    get_high_risk_subscribers(...)         — paginated query
    get_model_metrics(version)             — fetch ModelMetrics row

The service is designed to run safely inside a background thread:
  - Each function opens its own app context if needed (passed via g_app)
  - All DB writes use explicit session management
  - Failures are logged and never bubble up to the caller
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# Module-level cache: loaded once at startup, updated after retrain
_model_lock = threading.Lock()
_current_model = None
_current_version: str | None = None


def _get_cached_model():
    return _current_model, _current_version


def _set_cached_model(model, version: str):
    global _current_model, _current_version
    with _model_lock:
        _current_model = model
        _current_version = version


# ------------------------------------------------------------------ #
# Training                                                             #
# ------------------------------------------------------------------ #

def retrain_model(
    operator_id: str = "default",
    algorithm: str | None = None,
) -> dict:
    """
    Full training pipeline:
        simulate labels → extract features → train model →
        evaluate → persist (registry + ModelMetrics row) → update cache

    Returns a summary dict with version, metrics, and sample counts.
    """
    from app.ml.churn_features import build_training_dataset, FEATURE_NAMES
    from app.ml.model_factory import get_model
    from app.ml import churn_model_registry as registry
    from app.extensions import db
    from app.models.churn_ml_models import ModelMetrics

    t_start = time.time()
    logger.info(
        "[RETRAIN] starting — operator=%s algorithm=%s",
        operator_id, algorithm or "env-default",
    )

    # --- Stage 1: build dataset ---
    t1 = time.time()
    X, y, subscriber_ids = build_training_dataset(operator_id)
    logger.info(
        "[RETRAIN] dataset built — subscribers=%d X.shape=%s y.shape=%s "
        "churn_count=%d churn_rate=%.2f%% (%.1fs)",
        len(subscriber_ids), X.shape, y.shape,
        int(y.sum()) if len(y) else 0,
        100 * float(y.mean()) if len(y) else 0.0,
        time.time() - t1,
    )
    # #region agent log
    import json as _j
    try:
        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn_scoring_service.py:retrain_model:dataset", "hyp": "H-B", "runId": "run1", "msg": "dataset built", "data": {"n": len(X), "X_shape": str(X.shape), "y_shape": str(y.shape), "y_sum": int(y.sum()) if len(y) else 0, "subs": len(subscriber_ids)}}) + "\n")
    except Exception:
        pass
    # #endregion

    if len(X) < 10:
        msg = f"Insufficient training data: {len(X)} subscribers (need ≥ 10)"
        logger.warning("[RETRAIN] ABORTED — %s", msg)
        return {"error": msg, "samples": len(X)}

    # --- Stage 2: instantiate model ---
    model = get_model(algorithm)
    logger.info("[RETRAIN] model instantiated — algorithm=%s", model.algorithm)

    # --- Stage 3: train ---
    t2 = time.time()
    logger.info(
        "[RETRAIN] training started — algorithm=%s X.shape=%s pos=%d neg=%d",
        model.algorithm, X.shape, int(y.sum()), int(len(y) - y.sum()),
    )
    train_metrics = model.train(X, y, feature_names=FEATURE_NAMES)
    logger.info(
        "[RETRAIN] training complete — elapsed=%.1fs accuracy=%.3f precision=%.3f "
        "recall=%.3f f1=%.3f roc_auc=%.3f train_samples=%d features=%d",
        time.time() - t2,
        train_metrics.accuracy, train_metrics.precision,
        train_metrics.recall, train_metrics.f1, train_metrics.roc_auc,
        train_metrics.training_samples, train_metrics.feature_count,
    )

    # --- Stage 4: registry save ---
    version = registry.next_version(model.algorithm)
    metrics_dict = {
        # Hold-out test set metrics
        "accuracy": train_metrics.accuracy,
        "precision": train_metrics.precision,
        "recall": train_metrics.recall,
        "f1": train_metrics.f1,
        "roc_auc": train_metrics.roc_auc,
        "training_samples": train_metrics.training_samples,
        "feature_count": train_metrics.feature_count,
        # Cross-validation metrics
        "cv_roc_auc_mean": train_metrics.cv_roc_auc_mean,
        "cv_roc_auc_std": train_metrics.cv_roc_auc_std,
        "cv_f1_mean": train_metrics.cv_f1_mean,
        "cv_f1_std": train_metrics.cv_f1_std,
        # Threshold and importances
        "optimal_threshold": train_metrics.optimal_threshold,
        "feature_importances": train_metrics.feature_importances,
        "class_distribution": train_metrics.class_distribution,
        # Validation reports
        "confusion_matrix": train_metrics.confusion_matrix,
        "classification_report_dict": train_metrics.classification_report_dict,
    }
    t3 = time.time()
    saved_path = registry.save_model(model, version, metrics_dict)
    logger.info(
        "[RETRAIN] model saved — version=%s path=%s (%.1fs)",
        version, saved_path, time.time() - t3,
    )
    logger.info(
        "[RETRAIN] CV metrics — roc_auc=%.4f±%.4f  f1=%.4f±%.4f  optimal_threshold=%.4f",
        train_metrics.cv_roc_auc_mean, train_metrics.cv_roc_auc_std,
        train_metrics.cv_f1_mean, train_metrics.cv_f1_std,
        train_metrics.optimal_threshold,
    )

    # --- Stage 5: persist ModelMetrics to DB ---
    t4 = time.time()
    db_record = ModelMetrics(
        model_version=version,
        algorithm=model.algorithm,
        accuracy=train_metrics.accuracy,
        precision=train_metrics.precision,
        recall=train_metrics.recall,
        f1=train_metrics.f1,
        roc_auc=train_metrics.roc_auc,
        training_samples=train_metrics.training_samples,
        feature_count=train_metrics.feature_count,
        notes=train_metrics.notes,
        trained_at=datetime.utcnow(),
        cv_roc_auc_mean=train_metrics.cv_roc_auc_mean,
        cv_roc_auc_std=train_metrics.cv_roc_auc_std,
        cv_f1_mean=train_metrics.cv_f1_mean,
        cv_f1_std=train_metrics.cv_f1_std,
        optimal_threshold=train_metrics.optimal_threshold,
        feature_importances=train_metrics.feature_importances,
        confusion_matrix=train_metrics.confusion_matrix,
        classification_report=train_metrics.classification_report_dict,
    )
    try:
        db.session.add(db_record)
        db.session.commit()
        logger.info(
            "[RETRAIN] ModelMetrics committed to DB — version=%s (%.1fs)",
            version, time.time() - t4,
        )
        # #region agent log
        import json as _j
        try:
            with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn_scoring_service.py:retrain_model:db_commit", "hyp": "H-D", "runId": "run1", "msg": "DB commit OK", "data": {"version": version}}) + "\n")
        except Exception:
            pass
        # #endregion
    except Exception as _db_err:
        import json as _j, traceback as _tb
        _err_str = str(_db_err)
        logger.exception(
            "[RETRAIN] DB commit FAILED for version=%s — %s — "
            "model is saved to disk but metrics will NOT appear in the UI until DB is fixed",
            version, _err_str,
        )
        # #region agent log
        try:
            with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(time.time() * 1000), "loc": "churn_scoring_service.py:retrain_model:db_commit", "hyp": "H-D", "runId": "run1", "msg": "DB commit FAILED", "data": {"version": version, "error": _err_str[:400], "traceback": _tb.format_exc()[-600:]}}) + "\n")
        except Exception:
            pass
        # #endregion
        try:
            db.session.rollback()
        except Exception:
            pass
    if train_metrics.confusion_matrix:
        cm = train_metrics.confusion_matrix
        try:
            tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
            logger.info(
                "[RETRAIN] confusion matrix — TN=%d FP=%d FN=%d TP=%d",
                tn, fp, fn, tp,
            )
        except (IndexError, TypeError):
            pass
    if train_metrics.classification_report_dict:
        cr = train_metrics.classification_report_dict
        churn_cls = cr.get("churn", cr.get("1", {}))
        logger.info(
            "[RETRAIN] classification report — churn class: "
            "precision=%.4f recall=%.4f f1=%.4f support=%s",
            churn_cls.get("precision", 0),
            churn_cls.get("recall", 0),
            churn_cls.get("f1-score", 0),
            churn_cls.get("support", "?"),
        )

    # --- Stage 6: update in-memory cache ---
    _set_cached_model(model, version)
    logger.info(
        "[RETRAIN] complete — version=%s AUC=%.3f F1=%.3f CV_AUC=%.4f±%.4f "
        "optimal_threshold=%.4f samples=%d total_elapsed=%.1fs",
        version,
        train_metrics.roc_auc, train_metrics.f1,
        train_metrics.cv_roc_auc_mean, train_metrics.cv_roc_auc_std,
        train_metrics.optimal_threshold,
        len(X), time.time() - t_start,
    )

    return {
        "version": version,
        "algorithm": model.algorithm,
        "samples": len(X),
        "churn_rate": float(y.mean()) if len(y) else 0.0,
        "metrics": metrics_dict,
    }


# ------------------------------------------------------------------ #
# Scoring                                                              #
# ------------------------------------------------------------------ #

def score_all_subscribers(operator_id: str = "default") -> dict:
    """
    Score every subscriber for the given operator using the current model.
    SHAP explanations are computed and stored per subscriber.
    Falls back to rule-based scores if no model is loaded.

    Returns summary dict with counts.
    """
    from app.ml.churn_features import extract_features, FEATURE_NAMES
    from app.ml.churn_explainer import ChurnExplainer
    from app.extensions import db
    from app.models.subscriber_profile import SubscriberProfile
    from app.models.churn_ml_models import SubscriberChurnScore
    from app.ml.base_model import BaseChurnModel
    from app.ml import churn_model_registry as registry

    model, version = _get_cached_model()

    # Try loading from registry if not cached
    if model is None:
        model, version = registry.load_latest_model()
        if model:
            _set_cached_model(model, version)

    # Read optimal_threshold from the model's registry sidecar
    optimal_threshold: float = 0.5
    if version:
        optimal_threshold = float(
            registry.get_model_metadata(version).get("optimal_threshold", 0.5)
        )

    profiles = SubscriberProfile.query.filter_by(operator_id=operator_id).all()
    total = len(profiles)
    logger.info(
        "[SCORE] operator=%s total_subscribers=%d model_version=%s optimal_threshold=%.4f",
        operator_id, total, version or "rule_fallback", optimal_threshold,
    )
    if not profiles:
        logger.warning("[SCORE] operator=%s — no subscribers found, aborting", operator_id)
        return {"scored": 0, "error": "no subscribers found"}

    explainer: ChurnExplainer | None = None
    if model is not None:
        try:
            explainer = ChurnExplainer(model.get_booster(), FEATURE_NAMES)
            logger.info("[SCORE] SHAP explainer initialised successfully")
        except Exception:
            logger.exception("[SCORE] SHAP explainer init failed — continuing without SHAP")

    scored = 0
    errors = 0
    t_score_start = time.time()

    for profile in profiles:
        sid = profile.subscriber_id
        try:
            feat_vec, raw_vals = extract_features(sid, operator_id)

            if model is not None:
                prob = float(model.predict_proba(feat_vec.reshape(1, -1))[0])
            else:
                # Rule-based fallback: normalize risk_score_avg to 0-1
                prob = min(1.0, float(profile.risk_score_avg or 0) / 100)

            tier = BaseChurnModel.predict_risk_tier(prob)
            action = BaseChurnModel.recommend_retention_action(prob, raw_vals)

            shap_drivers = []
            if explainer and explainer.available:
                shap_drivers = explainer.explain(feat_vec)

            # Upsert (delete old + insert new for simplicity on SQLite)
            existing = SubscriberChurnScore.query.filter_by(
                subscriber_id=sid, operator_id=operator_id
            ).first()
            if existing:
                existing.churn_probability = prob
                existing.risk_tier = tier
                existing.retention_action = action
                existing.shap_top_drivers = shap_drivers
                existing.feature_snapshot = raw_vals
                existing.model_version = version or "rule_fallback"
                existing.scored_at = datetime.utcnow()
            else:
                db.session.add(SubscriberChurnScore(
                    subscriber_id=sid,
                    operator_id=operator_id,
                    churn_probability=prob,
                    risk_tier=tier,
                    retention_action=action,
                    shap_top_drivers=shap_drivers,
                    feature_snapshot=raw_vals,
                    model_version=version or "rule_fallback",
                    scored_at=datetime.utcnow(),
                ))
            scored += 1

        except Exception:
            logger.exception("[SCORE] scoring failed for subscriber %s", sid)
            errors += 1

        if (scored + errors) % 100 == 0 and (scored + errors) > 0:
            logger.info(
                "[SCORE] progress — operator=%s processed=%d/%d scored=%d errors=%d elapsed=%.1fs",
                operator_id, scored + errors, total, scored, errors,
                time.time() - t_score_start,
            )

    db.session.commit()
    elapsed_score = time.time() - t_score_start
    logger.info(
        "[SCORE] complete — operator=%s scored=%d errors=%d total=%d "
        "model_version=%s elapsed=%.1fs",
        operator_id, scored, errors, total,
        version or "rule_fallback", elapsed_score,
    )
    if errors > 0:
        logger.warning(
            "[SCORE] %d subscriber(s) failed scoring for operator=%s — "
            "check preceding [SCORE] log lines for details",
            errors, operator_id,
        )
    return {"scored": scored, "errors": errors, "model_version": version or "rule_fallback"}


def score_single_subscriber(
    subscriber_id: str,
    operator_id: str = "default",
) -> dict:
    """
    Score and explain one subscriber. Used by the churn_prediction agent.

    Returns:
        {
            "churn_probability":  float,
            "risk_tier":          str,
            "retention_action":   str,
            "model_version":      str,
            "optimal_threshold":  float,
            "shap_drivers":       list,   # backward-compat flat list
            "explanation":        dict,   # structured explain_full() output
        }
    or {} if model not available.
    """
    from app.ml.churn_features import extract_features, FEATURE_NAMES
    from app.ml.churn_explainer import ChurnExplainer
    from app.ml.base_model import BaseChurnModel
    from app.ml import churn_model_registry as registry

    model, version = _get_cached_model()
    if model is None:
        logger.debug(
            "[SCORE] score_single_subscriber — no model cached for %s", subscriber_id
        )
        return {}

    # Load optimal_threshold from registry sidecar
    optimal_threshold: float = 0.5
    if version:
        optimal_threshold = float(
            registry.get_model_metadata(version).get("optimal_threshold", 0.5)
        )

    try:
        feat_vec, raw_vals = extract_features(subscriber_id, operator_id)
        prob = float(model.predict_proba(feat_vec.reshape(1, -1))[0])
        tier = BaseChurnModel.predict_risk_tier(prob)
        action = BaseChurnModel.recommend_retention_action(prob, raw_vals)

        # ── Structured explanation via explain_full() ─────────────────── #
        explanation: dict = {
            "prediction": round(prob, 4),
            "risk_tier": tier,
            "top_drivers": [],
            "positive_drivers": [],
            "negative_drivers": [],
            "confidence": 0.0,
            "method": "unavailable",
        }
        shap_drivers: list = []
        try:
            explainer = ChurnExplainer(model.get_booster(), FEATURE_NAMES)
            explanation = explainer.explain_full(feat_vec, prob, tier)
            # Backward-compat flat list (callers that still use shap_drivers)
            shap_drivers = explanation.get("top_drivers", [])
            logger.debug(
                "[SCORE] %s — prob=%.4f tier=%s explanation_method=%s "
                "confidence=%.4f top_driver=%s",
                subscriber_id, prob, tier,
                explanation.get("method"),
                explanation.get("confidence", 0.0),
                shap_drivers[0].get("feature") if shap_drivers else "none",
            )
        except Exception:
            logger.warning(
                "[SCORE] explanation failed for %s — returning empty drivers",
                subscriber_id,
            )

        return {
            "churn_probability": round(prob, 4),
            "risk_tier": tier,
            "retention_action": action,
            "model_version": version or "unknown",
            "optimal_threshold": round(optimal_threshold, 4),
            "shap_drivers": shap_drivers,   # backward compat
            "explanation": explanation,     # rich structured output
        }
    except Exception:
        logger.exception("[SCORE] score_single_subscriber failed for %s", subscriber_id)
        return {}


# ------------------------------------------------------------------ #
# Querying                                                             #
# ------------------------------------------------------------------ #

def get_high_risk_subscribers(
    operator_id: str = "default",
    threshold: float = 0.6,
    page: int = 1,
    per_page: int = 50,
) -> dict:
    """Return paginated high-risk subscribers ordered by churn probability."""
    from app.models.churn_ml_models import SubscriberChurnScore

    threshold = max(0.0, min(1.0, threshold))
    query = (
        SubscriberChurnScore.query
        .filter(
            SubscriberChurnScore.operator_id == operator_id,
            SubscriberChurnScore.churn_probability >= threshold,
        )
        .order_by(SubscriberChurnScore.churn_probability.desc())
    )
    total = query.count()
    items = query.offset((page - 1) * per_page).limit(per_page).all()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
        "threshold": threshold,
        "items": [s.to_dict() for s in items],
    }


def get_model_metrics(version: str | None = None) -> dict | None:
    """Return the latest (or specified) ModelMetrics row as a dict."""
    from app.models.churn_ml_models import ModelMetrics

    if version:
        row = ModelMetrics.query.filter_by(model_version=version).first()
    else:
        row = ModelMetrics.query.order_by(ModelMetrics.trained_at.desc()).first()

    return row.to_dict() if row else None


def load_model_on_startup():
    """Called once at app startup to warm the in-memory model cache."""
    from app.ml import churn_model_registry as registry
    model, version = registry.load_latest_model()
    if model and version:
        _set_cached_model(model, version)
        logger.info("Churn model '%s' loaded into cache at startup", version)
    else:
        logger.info("No churn model found at startup — rule-based fallback active")
