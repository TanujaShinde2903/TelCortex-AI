# -*- coding: utf-8 -*-
"""
predictions blueprint
=====================
Exposes /api/predictions/* -- the single dashboard data-feed for all
business-intelligence predictions.

Endpoints
---------
GET /api/predictions/summary?operator_id=default
    Returns the five predictive-domain predictions (churn, fraud,
    congestion, revenue_leakage, tower_failure) sourced exclusively from
    PredictionService, plus five operational real-time metrics.

Every prediction envelope passes through ValidationService before being
returned, and a ``validation`` sub-object is embedded in each domain.

Graceful degradation: if the DB is empty or any domain fails, the slot
receives a structured ``status="unavailable"`` prediction so the
frontend always receives a complete, predictable shape.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

predictions_bp = Blueprint("predictions", __name__)
logger = logging.getLogger(__name__)

_LOG = "[PREDICT_ROUTE]"

# Canonical domain list (preserves UI order)
_DOMAINS = ("churn", "fraud", "congestion", "revenue_leakage", "tower_failure")


# ---------------------------------------------------------------------------
# Helper: safe unavailable envelope
# ---------------------------------------------------------------------------

def _unavailable(domain: str) -> dict:
    return {
        "probability":   0.0,
        "risk_level":    "LOW",
        "source":        "Unavailable",
        "confidence":    0,
        "timestamp":     datetime.now(timezone.utc).isoformat(),
        "model_version": "N/A",
        "domain":        domain,
        "status":        "unavailable",
        "details":       {},
        "drivers":       [],
        "error":         None,
        "entity":        None,
        "validation":    {"validated": False, "confidence": 0,
                          "warnings": [], "errors": ["No data available for this domain"]},
    }


# ---------------------------------------------------------------------------
# Domain prediction helpers
# ---------------------------------------------------------------------------

def _predict_churn(svc, val, operator_id: str) -> dict:
    """Predict churn for the highest-risk subscriber in recent scores."""
    try:
        from app.models.churn_ml_models import SubscriberChurnScore
        row = (
            SubscriberChurnScore.query
            .filter_by(operator_id=operator_id)
            .order_by(SubscriberChurnScore.churn_probability.desc())
            .first()
        )
        subscriber_id = row.subscriber_id if row else None

        if not subscriber_id:
            # Fall back to latest CDR caller
            from app.models.cdr import CDRRecord
            cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
            subscriber_id = cdr.caller_number if cdr else None

        if not subscriber_id:
            return _unavailable("churn")

        pred = svc.predict_churn(subscriber_id, operator_id)
        pred["entity"] = {"subscriber_id": subscriber_id}
        pred["validation"] = val.validate(pred, domain="churn")
        return pred
    except Exception as exc:
        logger.exception("%s churn domain failed", _LOG)
        p = _unavailable("churn")
        p["status"] = "error"
        p["error"] = str(exc)
        return p


def _predict_fraud(svc, val, operator_id: str) -> dict:
    """Predict fraud for the most recent CDR."""
    try:
        from app.models.cdr import CDRRecord
        cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
        if cdr is None:
            return _unavailable("fraud")

        features = {
            "callee_number":   getattr(cdr, "callee_number", ""),
            "duration":        float(getattr(cdr, "duration_seconds", 0) or 0),
            "billing_amount":  float(getattr(cdr, "billing_amount", 0) or 0),
            "signal_strength": float(getattr(cdr, "signal_strength", -70) or -70),
            "is_international": bool(getattr(cdr, "is_international", False)),
            "call_type":       getattr(cdr, "call_type", "voice"),
            "cell_tower_id":   getattr(cdr, "cell_tower_id", ""),
        }
        entity_id = getattr(cdr, "caller_number", "unknown")
        pred = svc.predict_fraud(features, entity_id, operator_id)
        pred["entity"] = {"cdr_id": str(cdr.id), "caller": entity_id}
        pred["validation"] = val.validate(pred, domain="fraud")
        return pred
    except Exception as exc:
        logger.exception("%s fraud domain failed", _LOG)
        p = _unavailable("fraud")
        p["status"] = "error"
        p["error"] = str(exc)
        return p


def _predict_congestion(svc, val, operator_id: str) -> dict:
    """Predict congestion for the most congested tower."""
    try:
        from app.models.congestion_models import TowerCongestionForecast
        row = (
            TowerCongestionForecast.query
            .filter_by(operator_id=operator_id)
            .order_by(TowerCongestionForecast.congestion_probability.desc())
            .first()
        )
        tower_id = row.tower_id if row else None

        if not tower_id:
            # Fall back to the most recently measured tower
            from app.models.network_metric import NetworkMetric
            nm = NetworkMetric.query.order_by(NetworkMetric.timestamp.desc()).first()
            tower_id = nm.cell_tower_id if nm else None

        if not tower_id:
            return _unavailable("congestion")

        pred = svc.predict_congestion(tower_id, operator_id)
        pred["entity"] = {"tower_id": tower_id}
        pred["validation"] = val.validate(pred, domain="congestion")
        return pred
    except Exception as exc:
        logger.exception("%s congestion domain failed", _LOG)
        p = _unavailable("congestion")
        p["status"] = "error"
        p["error"] = str(exc)
        return p


def _predict_revenue_leakage(svc, val, operator_id: str) -> dict:
    """Predict revenue leakage for the most recent CDR."""
    try:
        from app.models.cdr import CDRRecord
        cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
        if cdr is None:
            return _unavailable("revenue_leakage")

        features = {
            "call_type":       getattr(cdr, "call_type", "voice"),
            "duration":        float(getattr(cdr, "duration_seconds", 0) or 0),
            "billing_amount":  float(getattr(cdr, "billing_amount", 0) or 0),
            "data_usage_mb":   float(getattr(cdr, "data_usage_mb", 0) or 0),
            "is_international": bool(getattr(cdr, "is_international", False)),
            "status":          getattr(cdr, "status", "completed"),
        }
        entity_id = getattr(cdr, "caller_number", "unknown")
        pred = svc.predict_revenue_leakage(features, entity_id, operator_id)
        pred["entity"] = {"cdr_id": str(cdr.id), "caller": entity_id}
        pred["validation"] = val.validate(pred, domain="revenue_leakage")
        return pred
    except Exception as exc:
        logger.exception("%s revenue_leakage domain failed", _LOG)
        p = _unavailable("revenue_leakage")
        p["status"] = "error"
        p["error"] = str(exc)
        return p


def _predict_tower_failure(svc, val, operator_id: str) -> dict:
    """Predict tower failure for the tower with the worst network metrics."""
    try:
        from app.models.network_metric import NetworkMetric

        # Highest drop rate (or weakest signal) = most failure-prone
        nm = (
            NetworkMetric.query
            .order_by(NetworkMetric.dropped_call_rate.desc())
            .first()
        )
        tower_id = nm.cell_tower_id if nm else None

        if not tower_id:
            # Fall back to most recent forecast tower
            from app.models.congestion_models import TowerCongestionForecast
            row = TowerCongestionForecast.query.order_by(
                TowerCongestionForecast.forecasted_at.desc()
            ).first()
            tower_id = row.tower_id if row else None

        if not tower_id:
            return _unavailable("tower_failure")

        # Build CDR-derived metrics from the latest NetworkMetric for this tower
        metrics: dict = {}
        if nm and nm.cell_tower_id == tower_id:
            metrics = {
                "signal_strength_dbm":      getattr(nm, "avg_signal_strength", None),
                "drop_rate":                getattr(nm, "dropped_call_rate", None),
                "packet_loss_pct":          getattr(nm, "packet_loss_pct", None),
                "latency_ms":               getattr(nm, "avg_latency_ms", None),
                "connection_failures_1h":   getattr(nm, "connection_failures", None),
                "utilization_pct":          getattr(nm, "utilization_pct", None),
            }
            # Strip None values
            metrics = {k: v for k, v in metrics.items() if v is not None}

        pred = svc.predict_tower_failure(tower_id, operator_id, metrics or None)
        pred["entity"] = {"tower_id": tower_id}
        pred["validation"] = val.validate(pred, domain="tower_failure")
        return pred
    except Exception as exc:
        logger.exception("%s tower_failure domain failed", _LOG)
        p = _unavailable("tower_failure")
        p["status"] = "error"
        p["error"] = str(exc)
        return p


# ---------------------------------------------------------------------------
# Operational metrics helper
# ---------------------------------------------------------------------------

def _operational_metrics(operator_id: str) -> dict:
    """Real-time operational measurements - no ML involved."""
    result = {
        "active_towers":    0,
        "processed_cdrs":   0,
        "alerts_generated": 0,
        "tickets_created":  0,
        "avg_execution_ms": 0,
    }
    try:
        from app.extensions import db
        from sqlalchemy import func

        # Active towers: distinct towers with a NetworkMetric in the last 24 h
        from datetime import timedelta
        from app.models.network_metric import NetworkMetric
        cutoff = datetime.utcnow() - timedelta(hours=24)
        result["active_towers"] = (
            db.session.query(func.count(func.distinct(NetworkMetric.cell_tower_id)))
            .filter(NetworkMetric.timestamp >= cutoff)
            .scalar() or 0
        )

        # Processed CDRs
        from app.models.cdr import CDRRecord
        result["processed_cdrs"] = db.session.query(func.count(CDRRecord.id)).scalar() or 0

        # Alerts generated
        from app.models.alert import Alert
        result["alerts_generated"] = db.session.query(func.count(Alert.id)).scalar() or 0

        # Tickets created
        from app.models.ticket import Ticket
        result["tickets_created"] = db.session.query(func.count(Ticket.id)).scalar() or 0

        # Average agent execution time
        from app.models.agent_result import AgentResult
        result["avg_execution_ms"] = int(
            db.session.query(func.avg(AgentResult.processing_time_ms))
            .filter(AgentResult.processing_time_ms.isnot(None))
            .scalar() or 0
        )
    except Exception:
        logger.exception("%s operational metrics query failed", _LOG)

    return result


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------

@predictions_bp.route("/summary", methods=["GET"])
def predictions_summary():
    """
    GET /api/predictions/summary?operator_id=default

    Returns all five BI prediction domains plus operational real-time metrics.
    Never raises -- every domain degrades to ``status="unavailable"``.
    """
    operator_id = request.args.get("operator_id", "default")

    from app.services.prediction_service import get_prediction_service
    from app.services.validation_service  import get_validation_service

    svc = get_prediction_service()
    val = get_validation_service()

    predictions: dict[str, dict] = {}

    predictions["churn"]           = _predict_churn(svc, val, operator_id)
    predictions["fraud"]           = _predict_fraud(svc, val, operator_id)
    predictions["congestion"]      = _predict_congestion(svc, val, operator_id)
    predictions["revenue_leakage"] = _predict_revenue_leakage(svc, val, operator_id)
    predictions["tower_failure"]   = _predict_tower_failure(svc, val, operator_id)

    operational = _operational_metrics(operator_id)

    return jsonify({
        "status":       "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "operator_id":  operator_id,
        "predictions":  predictions,
        "operational":  operational,
    })
