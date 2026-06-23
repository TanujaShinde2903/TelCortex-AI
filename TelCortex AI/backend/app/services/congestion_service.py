"""
congestion_service — Orchestrates tower congestion forecasting.

Public API:
    forecast_tower(tower_id, operator_id, horizon_hours)
        → dict with predicted_utilization, congestion_probability, series, drivers

    forecast_all_towers(operator_id)
        → dict with per-tower summaries, top congested towers, fleet stats

    retrain_models(operator_id)
        → dict with training results per model type

    get_tower_forecast_history(tower_id, operator_id, limit)
        → list of past forecast records

    get_fleet_congestion_summary(operator_id)
        → aggregated fleet-level congestion statistics

    get_model_health(operator_id)
        → XGBoost + Prophet model versions and evaluation metrics

    load_models_on_startup()
        → warm the in-memory XGBoost cache

All functions are safe to call from background threads.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# ── Module-level model cache (XGBoost — global, loaded once) ──────────── #
_model_lock = threading.Lock()
_xgb_model = None
_xgb_version: str | None = None


def _get_xgb() -> tuple:
    return _xgb_model, _xgb_version


def _set_xgb(model, version: str) -> None:
    global _xgb_model, _xgb_version
    with _model_lock:
        _xgb_model = model
        _xgb_version = version


# ── Ensemble weights ───────────────────────────────────────────────────── #
_PROPHET_WEIGHT = 0.40
_XGB_WEIGHT = 0.60


# ================================================================== #
# Core forecast                                                        #
# ================================================================== #

def forecast_tower(
    tower_id: str,
    operator_id: str = "default",
    horizon_hours: int = 4,
) -> dict:
    """
    Run the full ensemble forecast for one tower.

    Steps:
      1. Fetch live feature vector + utilization series
      2. XGBoost: single-step prediction from feature vector
      3. Prophet: multi-step horizon series (if model available)
      4. Ensemble: weighted blend of both
      5. Persist result to tower_congestion_forecasts
      6. Return enriched dict

    Returns:
        {
            tower_id, operator_id, forecasted_at, horizon_minutes,
            predicted_utilization, congestion_probability, confidence_score,
            congestion_tier, current_utilization, model_type, model_version,
            forecast_series, top_drivers
        }
    """
    from app.ml.congestion.features import (
        extract_live_features,
        get_utilization_series,
        congestion_probability_from_utilization,
        CONGESTION_THRESHOLD_PCT,
    )
    from app.ml.congestion import registry
    from app.ml.congestion.prophet_forecaster import ProphetCongestionForecaster

    t0 = time.time()
    now = datetime.utcnow()

    # ── 1. Live feature vector ────────────────────────────────────────── #
    feat_vec, raw_vals = extract_live_features(tower_id, operator_id)
    current_util = raw_vals.get("utilization_pct", 0.0)
    current_users = int(raw_vals.get("active_users", 0))
    current_throughput = raw_vals.get("throughput_mbps", 0.0)
    current_latency = raw_vals.get("latency_ms", 0.0)
    current_pkt_loss = raw_vals.get("packet_loss_pct", 0.0)

    # ── 2. XGBoost prediction ─────────────────────────────────────────── #
    xgb_model, xgb_version = _get_xgb()
    if xgb_model is None:
        xgb_model, xgb_version = registry.load_latest_xgboost_model()
        if xgb_model:
            _set_xgb(xgb_model, xgb_version)

    xgb_util: float | None = None
    top_drivers: list[dict] = []
    if xgb_model and xgb_model.is_fitted():
        try:
            xgb_util = xgb_model.predict_utilization(feat_vec)
            top_drivers = xgb_model.explain_prediction(feat_vec, top_n=10)
        except Exception:
            logger.exception("[CONG-SVC] XGBoost predict failed for tower=%s", tower_id)

    # ── 3. Prophet forecast ───────────────────────────────────────────── #
    prophet_result = None
    prophet_model, prophet_version = registry.load_prophet_model(tower_id)
    if prophet_model and prophet_model.is_fitted():
        try:
            series = get_utilization_series(tower_id, operator_id, hours=24)
            prophet_result = prophet_model.fit_and_forecast(
                series, horizon_hours=horizon_hours, version=prophet_version or "v1"
            )
        except Exception:
            logger.exception("[CONG-SVC] Prophet forecast failed for tower=%s", tower_id)

    # ── 4. Ensemble ───────────────────────────────────────────────────── #
    if xgb_util is not None and prophet_result and prophet_result.peak_utilization > 0:
        final_util = (_XGB_WEIGHT * xgb_util
                      + _PROPHET_WEIGHT * prophet_result.peak_utilization)
        model_type = "ensemble"
        model_version = f"xgb:{xgb_version or 'cached'}|prophet:{prophet_version or 'v1'}"
        confidence = round(
            _XGB_WEIGHT * 0.75 + _PROPHET_WEIGHT * prophet_result.confidence_score, 4
        )
        forecast_series = prophet_result.point_forecasts
    elif xgb_util is not None:
        final_util = xgb_util
        model_type = "xgboost"
        model_version = xgb_version or "unknown"
        confidence = 0.72
        forecast_series = _build_xgb_series(xgb_util, current_util, horizon_hours)
    elif prophet_result and prophet_result.peak_utilization > 0:
        final_util = prophet_result.peak_utilization
        model_type = "prophet"
        model_version = prophet_version or "v1"
        confidence = prophet_result.confidence_score
        forecast_series = prophet_result.point_forecasts
    else:
        # Rule-based fallback: project current utilization with slight decay
        final_util = current_util * 0.95
        model_type = "rule_fallback"
        model_version = "N/A"
        confidence = 0.45
        forecast_series = _build_xgb_series(final_util, current_util, horizon_hours)
        logger.info(
            "[CONG-SVC] tower=%s using rule fallback (no model trained)", tower_id
        )

    final_util = round(float(np.clip(final_util, 0.0, 100.0)), 2)
    cong_prob = congestion_probability_from_utilization(final_util)
    tier = _util_to_tier(cong_prob)

    # ── 5. Persist ────────────────────────────────────────────────────── #
    _persist_forecast(
        tower_id=tower_id,
        operator_id=operator_id,
        now=now,
        horizon_minutes=horizon_hours * 60,
        predicted_util=final_util,
        cong_prob=cong_prob,
        confidence=confidence,
        tier=tier,
        current_util=current_util,
        current_users=current_users,
        current_throughput=current_throughput,
        current_latency=current_latency,
        current_pkt_loss=current_pkt_loss,
        model_type=model_type,
        model_version=model_version,
        feature_snapshot=raw_vals,
        forecast_series=forecast_series,
        top_drivers=top_drivers,
    )

    logger.info(
        "[CONG-SVC] tower=%s forecast — util=%.1f%% cong_prob=%.2f "
        "tier=%s model=%s elapsed=%.2fs",
        tower_id, final_util, cong_prob, tier, model_type, time.time() - t0,
    )

    return {
        "tower_id": tower_id,
        "operator_id": operator_id,
        "forecasted_at": now.isoformat() + "Z",
        "horizon_minutes": horizon_hours * 60,
        "predicted_utilization": final_util,
        "congestion_probability": cong_prob,
        "confidence_score": confidence,
        "congestion_tier": tier,
        "current_utilization": round(current_util, 2),
        "current_active_users": current_users,
        "current_throughput_mbps": round(current_throughput, 2),
        "current_latency_ms": round(current_latency, 2),
        "current_packet_loss_pct": round(current_pkt_loss, 2),
        "model_type": model_type,
        "model_version": model_version,
        "forecast_series": forecast_series,
        "top_drivers": top_drivers,
    }


# ================================================================== #
# Fleet-wide forecast                                                  #
# ================================================================== #

def forecast_all_towers(operator_id: str = "default") -> dict:
    """
    Run forecast_tower() for every tower in the operator's network.

    Returns:
        {
            total_towers, forecasted, errors,
            top_congested: list[{tower_id, congestion_probability, tier}],
            fleet_avg_utilization, fleet_avg_congestion_prob,
            towers: list[summary_dict],
            elapsed_seconds
        }
    """
    from app.models.tower import Tower

    t0 = time.time()
    towers = Tower.query.filter_by(operator_id=operator_id).all()
    if not towers:
        logger.warning("[CONG-SVC] no towers found for operator=%s", operator_id)
        return {"total_towers": 0, "forecasted": 0, "errors": 0, "towers": []}

    tower_ids = [t.tower_id for t in towers]
    logger.info(
        "[CONG-SVC] fleet forecast — operator=%s towers=%d",
        operator_id, len(tower_ids),
    )

    results, errors = [], 0
    for tid in tower_ids:
        try:
            r = forecast_tower(tid, operator_id, horizon_hours=4)
            results.append(r)
        except Exception:
            logger.exception("[CONG-SVC] fleet forecast failed for tower=%s", tid)
            errors += 1

    utils = [r["predicted_utilization"] for r in results]
    probs = [r["congestion_probability"] for r in results]

    top_congested = sorted(
        [{"tower_id": r["tower_id"],
          "congestion_probability": r["congestion_probability"],
          "predicted_utilization": r["predicted_utilization"],
          "congestion_tier": r["congestion_tier"]}
         for r in results],
        key=lambda x: -x["congestion_probability"],
    )[:10]

    fleet_avg_util = round(float(np.mean(utils)) if utils else 0.0, 2)
    fleet_avg_prob = round(float(np.mean(probs)) if probs else 0.0, 4)
    elapsed = round(time.time() - t0, 2)

    logger.info(
        "[CONG-SVC] fleet forecast done — forecasted=%d errors=%d "
        "avg_util=%.1f%% avg_cong=%.2f elapsed=%.1fs",
        len(results), errors, fleet_avg_util, fleet_avg_prob, elapsed,
    )
    return {
        "total_towers": len(tower_ids),
        "forecasted": len(results),
        "errors": errors,
        "fleet_avg_utilization": fleet_avg_util,
        "fleet_avg_congestion_prob": fleet_avg_prob,
        "top_congested": top_congested,
        "towers": [
            {k: v for k, v in r.items() if k not in ("forecast_series", "top_drivers")}
            for r in results
        ],
        "elapsed_seconds": elapsed,
    }


# ================================================================== #
# Model training                                                       #
# ================================================================== #

def retrain_models(operator_id: str = "default") -> dict:
    """
    Retrain XGBoost (global) and Prophet (per-tower) models.

    Returns summary dict with version, metrics, elapsed time.
    Safe to call from a background thread.
    """
    from app.models.tower import Tower
    from app.ml.congestion.features import build_global_feature_matrix
    from app.ml.congestion.xgboost_forecaster import XGBoostCongestionModel
    from app.ml.congestion.prophet_forecaster import ProphetCongestionForecaster
    from app.ml.congestion import registry
    from app.extensions import db
    from app.models.congestion_models import CongestionModelVersion

    t0 = time.time()
    logger.info("[CONG-SVC] retrain starting — operator=%s", operator_id)
    results: dict = {"xgboost": {}, "prophet": {}, "elapsed_seconds": 0.0}

    towers = Tower.query.filter_by(operator_id=operator_id).all()
    tower_ids = [t.tower_id for t in towers]
    if not tower_ids:
        logger.warning("[CONG-SVC] retrain: no towers found for operator=%s", operator_id)
        return {"error": "no towers found", "operator_id": operator_id}

    # ── XGBoost: global model ─────────────────────────────────────────── #
    logger.info("[CONG-SVC] building global feature matrix from %d towers", len(tower_ids))
    X, y, _, _ = build_global_feature_matrix(tower_ids, operator_id, hours=168)

    if len(X) < 50:
        logger.warning(
            "[CONG-SVC] XGBoost retrain aborted — only %d samples (need ≥ 50)", len(X)
        )
        results["xgboost"] = {"error": f"insufficient data: {len(X)} samples"}
    else:
        xgb_model = XGBoostCongestionModel()
        xgb_metrics = xgb_model.train(X, y, horizon_steps=6)
        xgb_version = registry.next_version("xgboost")
        registry.save_model(xgb_model, xgb_version, {
            "mae": xgb_metrics.mae, "rmse": xgb_metrics.rmse,
            "mape": xgb_metrics.mape, "r2": xgb_metrics.r2,
            "congestion_precision": xgb_metrics.congestion_precision,
            "congestion_recall": xgb_metrics.congestion_recall,
            "congestion_f1": xgb_metrics.congestion_f1,
            "congestion_auc": xgb_metrics.congestion_auc,
            "training_samples": xgb_metrics.training_samples,
            "test_samples": xgb_metrics.test_samples,
            "feature_count": xgb_metrics.feature_count,
            "feature_importances": xgb_metrics.feature_importances,
            "notes": xgb_metrics.notes,
        })
        _set_xgb(xgb_model, xgb_version)

        _save_model_version_record(
            db=db,
            model_version=xgb_version,
            model_type="xgboost",
            scope="global",
            operator_id=operator_id,
            metrics=xgb_metrics,
            CongestionModelVersion=CongestionModelVersion,
        )

        results["xgboost"] = {
            "version": xgb_version,
            "training_samples": xgb_metrics.training_samples,
            "mae": round(xgb_metrics.mae, 3),
            "rmse": round(xgb_metrics.rmse, 3),
            "r2": round(xgb_metrics.r2, 4),
            "congestion_f1": round(xgb_metrics.congestion_f1, 4),
        }
        logger.info(
            "[CONG-SVC] XGBoost retrain done — version=%s MAE=%.2f R²=%.4f",
            xgb_version, xgb_metrics.mae, xgb_metrics.r2,
        )

    # ── Prophet: per-tower models ─────────────────────────────────────── #
    from app.ml.congestion.features import get_utilization_series
    prophet_summaries = []
    for tid in tower_ids:
        try:
            series = get_utilization_series(tid, operator_id, hours=168)
            if len(series) < 50:
                logger.debug("[CONG-SVC] Prophet skip tower=%s (rows=%d)", tid, len(series))
                continue
            forecaster = ProphetCongestionForecaster(tower_id=tid)
            p_result = forecaster.fit_and_forecast(series, horizon_hours=4, version="v1")
            p_prefix = registry.prophet_version_prefix(tid)
            p_version = registry.next_version(p_prefix)
            registry.save_model(forecaster, p_version, {
                "mae": p_result.mae, "rmse": p_result.rmse,
                "training_samples": p_result.training_samples,
                "notes": p_result.notes,
            })
            _save_model_version_record(
                db=db,
                model_version=p_version,
                model_type="prophet",
                scope=tid,
                operator_id=operator_id,
                metrics=None,
                prophet_mae=p_result.mae,
                prophet_rmse=p_result.rmse,
                prophet_samples=p_result.training_samples,
                prophet_notes=p_result.notes,
                CongestionModelVersion=CongestionModelVersion,
            )
            prophet_summaries.append({
                "tower_id": tid,
                "version": p_version,
                "mae": round(p_result.mae, 3),
                "training_samples": p_result.training_samples,
            })
        except Exception:
            logger.exception("[CONG-SVC] Prophet retrain failed for tower=%s", tid)

    results["prophet"] = {
        "towers_trained": len(prophet_summaries),
        "summaries": prophet_summaries[:5],
    }
    results["elapsed_seconds"] = round(time.time() - t0, 2)
    logger.info(
        "[CONG-SVC] retrain complete — xgb=%s prophet_towers=%d elapsed=%.1fs",
        results["xgboost"].get("version", "failed"),
        len(prophet_summaries),
        results["elapsed_seconds"],
    )
    return results


# ================================================================== #
# Query helpers                                                        #
# ================================================================== #

def get_tower_forecast_history(
    tower_id: str,
    operator_id: str = "default",
    limit: int = 24,
) -> list[dict]:
    from app.models.congestion_models import TowerCongestionForecast

    rows = (
        TowerCongestionForecast.query
        .filter_by(tower_id=tower_id, operator_id=operator_id)
        .order_by(TowerCongestionForecast.forecasted_at.desc())
        .limit(limit)
        .all()
    )
    return [r.to_summary_dict() for r in rows]


def get_fleet_congestion_summary(operator_id: str = "default") -> dict:
    """
    Return fleet-level stats from the latest forecast per tower.
    No new forecasts are generated — reads from DB only.
    """
    from app.models.congestion_models import TowerCongestionForecast
    from sqlalchemy import func

    cutoff = datetime.utcnow() - timedelta(hours=2)
    rows = (
        TowerCongestionForecast.query
        .filter(
            TowerCongestionForecast.operator_id == operator_id,
            TowerCongestionForecast.forecasted_at >= cutoff,
        )
        .all()
    )

    if not rows:
        return {"total_towers": 0, "data_age_hours": 2, "tiers": {}}

    latest_per_tower: dict[str, TowerCongestionForecast] = {}
    for r in rows:
        if (r.tower_id not in latest_per_tower
                or r.forecasted_at > latest_per_tower[r.tower_id].forecasted_at):
            latest_per_tower[r.tower_id] = r

    tier_counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    probs, utils = [], []
    for r in latest_per_tower.values():
        tier_counts[r.congestion_tier] = tier_counts.get(r.congestion_tier, 0) + 1
        probs.append(r.congestion_probability)
        utils.append(r.predicted_utilization or 0.0)

    return {
        "total_towers": len(latest_per_tower),
        "fleet_avg_congestion_prob": round(float(np.mean(probs)), 4),
        "fleet_avg_utilization": round(float(np.mean(utils)), 2),
        "tiers": tier_counts,
        "top_congested": sorted(
            [{"tower_id": r.tower_id,
              "congestion_probability": r.congestion_probability,
              "predicted_utilization": r.predicted_utilization,
              "congestion_tier": r.congestion_tier}
             for r in latest_per_tower.values()],
            key=lambda x: -x["congestion_probability"],
        )[:10],
    }


def get_model_health(operator_id: str = "default") -> dict:
    from app.models.congestion_models import CongestionModelVersion

    xgb_row = (
        CongestionModelVersion.query
        .filter_by(model_type="xgboost", operator_id=operator_id)
        .order_by(CongestionModelVersion.trained_at.desc())
        .first()
    )
    prophet_count = (
        CongestionModelVersion.query
        .filter_by(model_type="prophet", operator_id=operator_id)
        .count()
    )
    return {
        "xgboost": xgb_row.to_dict() if xgb_row else None,
        "prophet_tower_models": prophet_count,
        "xgboost_cached": _xgb_model is not None,
    }


def load_models_on_startup() -> None:
    from app.ml.congestion import registry
    model, version = registry.load_latest_xgboost_model()
    if model and version:
        _set_xgb(model, version)
        logger.info("[CONG-SVC] XGBoost model '%s' warmed at startup", version)
    else:
        logger.info("[CONG-SVC] no congestion model found at startup — rule fallback active")


# ================================================================== #
# Internal helpers                                                     #
# ================================================================== #

def _util_to_tier(cong_prob: float) -> str:
    if cong_prob >= 0.80:
        return "critical"
    if cong_prob >= 0.60:
        return "high"
    if cong_prob >= 0.40:
        return "medium"
    return "low"


def _build_xgb_series(
    predicted_util: float, current_util: float, horizon_hours: int
) -> list[dict]:
    """
    Build a synthetic hourly forecast series when only XGBoost point
    prediction is available (no Prophet series).
    Uses linear interpolation from current to predicted over the horizon.
    """
    from app.ml.congestion.features import congestion_probability_from_utilization

    now = datetime.utcnow()
    points = []
    n = horizon_hours
    for h in range(1, n + 1):
        frac = h / n
        util = current_util + (predicted_util - current_util) * frac
        util = round(float(np.clip(util, 0.0, 100.0)), 2)
        ts = (now + timedelta(hours=h)).isoformat() + "Z"
        points.append({
            "ts": ts,
            "predicted_utilization": util,
            "congestion_probability": congestion_probability_from_utilization(util),
            "yhat_lower": round(max(0.0, util - 8.0), 2),
            "yhat_upper": round(min(100.0, util + 8.0), 2),
        })
    return points


def _persist_forecast(
    tower_id, operator_id, now, horizon_minutes, predicted_util, cong_prob,
    confidence, tier, current_util, current_users, current_throughput,
    current_latency, current_pkt_loss, model_type, model_version,
    feature_snapshot, forecast_series, top_drivers,
) -> None:
    try:
        from app.extensions import db
        from app.models.congestion_models import TowerCongestionForecast

        record = TowerCongestionForecast(
            tower_id=tower_id,
            operator_id=operator_id,
            forecasted_at=now,
            horizon_minutes=horizon_minutes,
            valid_until=now + timedelta(minutes=horizon_minutes),
            predicted_utilization=predicted_util,
            congestion_probability=cong_prob,
            confidence_score=confidence,
            congestion_tier=tier,
            current_utilization=current_util,
            current_active_users=current_users,
            current_throughput_mbps=current_throughput,
            current_latency_ms=current_latency,
            current_packet_loss_pct=current_pkt_loss,
            model_type=model_type,
            model_version=model_version,
            feature_snapshot=feature_snapshot,
            forecast_series=forecast_series,
            top_drivers=top_drivers,
        )
        db.session.add(record)
        db.session.commit()
    except Exception:
        logger.exception("[CONG-SVC] persist failed for tower=%s", tower_id)
        try:
            from app.extensions import db as _db
            _db.session.rollback()
        except Exception:
            pass


def _save_model_version_record(
    db, model_version, model_type, scope, operator_id,
    metrics=None, prophet_mae=0.0, prophet_rmse=0.0,
    prophet_samples=0, prophet_notes="",
    CongestionModelVersion=None,
) -> None:
    try:
        if metrics is not None:
            record = CongestionModelVersion(
                model_version=model_version,
                model_type=model_type,
                scope=scope,
                operator_id=operator_id,
                trained_at=datetime.utcnow(),
                training_samples=metrics.training_samples,
                feature_count=metrics.feature_count,
                mae=metrics.mae,
                rmse=metrics.rmse,
                mape=metrics.mape,
                r2=metrics.r2,
                congestion_precision=metrics.congestion_precision,
                congestion_recall=metrics.congestion_recall,
                congestion_f1=metrics.congestion_f1,
                congestion_auc=metrics.congestion_auc,
                forecast_horizon_minutes=60,
                notes=metrics.notes,
                feature_importances=metrics.feature_importances,
            )
        else:
            record = CongestionModelVersion(
                model_version=model_version,
                model_type=model_type,
                scope=scope,
                operator_id=operator_id,
                trained_at=datetime.utcnow(),
                training_samples=prophet_samples,
                feature_count=0,
                mae=prophet_mae,
                rmse=prophet_rmse,
                forecast_horizon_minutes=240,
                notes=prophet_notes,
            )
        db.session.add(record)
        db.session.commit()
    except Exception:
        logger.exception("[CONG-SVC] DB version record save failed — version=%s", model_version)
        try:
            db.session.rollback()
        except Exception:
            pass
