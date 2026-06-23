"""
Congestion Forecasting API — /api/congestion/*

Endpoints:
    GET  /api/congestion/fleet           — fleet-level congestion summary (from DB)
    GET  /api/congestion/towers          — live forecast for all towers (triggers models)
    GET  /api/congestion/towers/<id>     — single-tower forecast (triggers model)
    GET  /api/congestion/towers/<id>/history  — past forecast records for a tower
    GET  /api/congestion/model/health    — model versions and evaluation metrics
    POST /api/congestion/retrain         — admin: trigger background model retrain

Query parameters:
    operator_id     — tenant identifier (falls back to default)
    horizon_hours   — forecast window in hours (default 4, max 24)
"""
from __future__ import annotations

import logging
import threading

from flask import Blueprint, current_app, jsonify, request

from app.utils.auth_decorators import role_required
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)
congestion_bp = Blueprint("congestion", __name__)


# ------------------------------------------------------------------ #
# GET /api/congestion/fleet                                            #
# ------------------------------------------------------------------ #

@congestion_bp.get("/fleet")
def fleet_summary():
    """
    Return aggregated fleet congestion stats from the latest DB-persisted
    forecasts (no new inference triggered — fast read path).

    Response:
        {total_towers, fleet_avg_utilization, fleet_avg_congestion_prob,
         tiers: {critical, high, medium, low},
         top_congested: [...]}
    """
    from app.services import congestion_service

    operator_id = get_operator_id(request)
    try:
        data = congestion_service.get_fleet_congestion_summary(operator_id)
        return jsonify({"status": "ok", "data": data})
    except Exception as exc:
        logger.exception("[CONG-API] fleet_summary failed")
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/congestion/towers                                           #
# ------------------------------------------------------------------ #

@congestion_bp.get("/towers")
def forecast_all():
    """
    Trigger live forecasts for all towers, persist, and return summaries.
    This is a heavy call — frontend should debounce to ≤ once per minute.

    Query params:
        horizon_hours  — 1–24, default 4
    """
    from app.services import congestion_service

    operator_id = get_operator_id(request)
    horizon_hours = min(24, max(1, int(request.args.get("horizon_hours", 4))))

    try:
        data = congestion_service.forecast_all_towers(operator_id)
        return jsonify({"status": "ok", "data": data})
    except Exception as exc:
        logger.exception("[CONG-API] forecast_all failed")
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/congestion/towers/<tower_id>                               #
# ------------------------------------------------------------------ #

@congestion_bp.get("/towers/<string:tower_id>")
def forecast_single(tower_id: str):
    """
    Run and return the full ensemble forecast for one tower.

    Response includes:
        predicted_utilization, congestion_probability, confidence_score,
        congestion_tier, forecast_series (hourly points), top_drivers (SHAP)
    """
    from app.services import congestion_service

    operator_id = get_operator_id(request)
    horizon_hours = min(24, max(1, int(request.args.get("horizon_hours", 4))))

    try:
        data = congestion_service.forecast_tower(tower_id, operator_id, horizon_hours)
        return jsonify({"status": "ok", "data": data})
    except Exception as exc:
        logger.exception("[CONG-API] forecast_single failed tower=%s", tower_id)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/congestion/towers/<tower_id>/history                        #
# ------------------------------------------------------------------ #

@congestion_bp.get("/towers/<string:tower_id>/history")
def forecast_history(tower_id: str):
    """
    Return past forecast records for a tower (read-only, no inference).

    Query params:
        limit  — number of records, default 24 (max 168)
    """
    from app.services import congestion_service

    operator_id = get_operator_id(request)
    limit = min(168, max(1, int(request.args.get("limit", 24))))

    try:
        records = congestion_service.get_tower_forecast_history(
            tower_id, operator_id, limit
        )
        return jsonify({"status": "ok", "tower_id": tower_id, "data": records})
    except Exception as exc:
        logger.exception("[CONG-API] history failed tower=%s", tower_id)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/congestion/model/health                                     #
# ------------------------------------------------------------------ #

@congestion_bp.get("/model/health")
def model_health():
    """
    Return the latest XGBoost and Prophet model versions with eval metrics.

    Response:
        {xgboost: {version, mae, rmse, r2, congestion_f1, ...},
         prophet_tower_models: int,
         xgboost_cached: bool}
    """
    from app.services import congestion_service

    operator_id = get_operator_id(request)
    try:
        data = congestion_service.get_model_health(operator_id)
        return jsonify({"status": "ok", "data": data})
    except Exception as exc:
        logger.exception("[CONG-API] model_health failed")
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# POST /api/congestion/retrain                                         #
# ------------------------------------------------------------------ #

@congestion_bp.post("/retrain")
@role_required("admin")
def retrain():
    """
    Admin-only: trigger background model retrain (XGBoost + Prophet).

    The retrain runs in a background thread so this endpoint returns
    immediately with status "started".

    Body (JSON, optional):
        { "operator_id": "..." }
    """
    body = request.get_json(silent=True) or {}
    operator_id = body.get("operator_id") or get_operator_id(request)
    app = current_app._get_current_object()

    def _retrain_thread():
        with app.app_context():
            from app.services import congestion_service
            try:
                result = congestion_service.retrain_models(operator_id)
                logger.info(
                    "[CONG-API] retrain complete — xgb=%s prophet_towers=%d elapsed=%.1fs",
                    result.get("xgboost", {}).get("version", "N/A"),
                    result.get("prophet", {}).get("towers_trained", 0),
                    result.get("elapsed_seconds", 0),
                )
            except Exception:
                logger.exception("[CONG-API] retrain thread failed")

    t = threading.Thread(target=_retrain_thread, name="cong-retrain", daemon=True)
    t.start()
    logger.info("[CONG-API] retrain thread started for operator=%s", operator_id)

    return jsonify({
        "status": "started",
        "message": "Congestion model retrain started in background. "
                   "Check /api/congestion/model/health in ~60–120 seconds.",
        "operator_id": operator_id,
    })
