"""
AI Command Center — correlates alerts, agents, SLA, tickets, and network metrics
into unified operational intelligence for executive and NOC-style consumption.

All business-intelligence risk scores (churn, fraud, congestion, revenue leakage,
tower failure) come exclusively from PredictionService and are validated by
ValidationService before use.  Independent additive scoring formulas have been
removed in favour of ML-backed probabilities.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func

from app.extensions import db
from app.models.agent_result import AgentResult
from app.models.alert import Alert
from app.models.cdr import CDRRecord
from app.models.network_metric import NetworkMetric
from app.models.ticket import Ticket
from app.services.multi_agent_orchestration import (
    apply_negotiation_to_incidents,
    build_multi_agent_orchestration_payload,
)
from app.services.predictive_incident_engine import (
    alert_escalation_metrics,
    build_business_impact_simulation,
    build_operations_timeline,
    build_predictive_escalation_insights,
    build_recovery_strategy_actions,
    churn_risk_velocity,
    enrich_incidents_autonomous_priority,
    qos_risk_velocity,
)

logger = logging.getLogger(__name__)

_LOG_CC = "[CC-svc]"

AGENT_DISPLAY = {
    "fraud_detection": "Fraud Detection",
    "network_anomaly": "Network Anomaly",
    "qos_monitor": "QoS Monitoring",
    "churn_prediction": "Churn Prediction",
    "revenue_leakage": "Revenue Leakage",
    "timeseries_analyzer": "SLA / Time-Series",
}

ZONE_NAMES = [
    "Vijayawada telecom cluster",
    "South Zone access ring",
    "Hyderabad metro mesh",
    "Chennai coastal corridor",
]

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}

# ---------------------------------------------------------------------------
# Domain weights for executive risk — must sum to 1.0.
# Fraud and tower-failure are primary operational drivers; congestion affects
# network throughput; revenue leakage is a financial signal; churn is a
# business-layer lagging indicator.
# All probabilities come exclusively from PredictionService.
# ---------------------------------------------------------------------------
_DOMAIN_WEIGHTS: dict[str, float] = {
    "fraud":           0.30,
    "tower_failure":   0.25,
    "congestion":      0.20,
    "revenue_leakage": 0.15,
    "churn":           0.10,
}


def _domain_unavailable(domain: str) -> dict[str, Any]:
    """Return a well-formed unavailable prediction envelope."""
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
        "validation":    {"validated": False, "confidence": 0, "checks": [], "hard_fail": True},
    }


# Maps predictive-insight types to PredictionService domains for provenance.
_INSIGHT_DOMAIN_MAP: dict[str, str] = {
    "ran_congestion":             "congestion",
    "latency_qos":                "tower_failure",
    "subscriber_dissatisfaction": "churn",
    "sla_financial":              "revenue_leakage",
    "escalation_velocity":        "fraud",
    "churn_acceleration":         "churn",
    "operations_backlog":         "tower_failure",
    "qos_trajectory":             "tower_failure",
}

_DOMAIN_LABELS: dict[str, str] = {
    "fraud":           "Fraud",
    "tower_failure":   "TowerFailure",
    "congestion":      "Congestion",
    "revenue_leakage": "RevenueLeakage",
    "churn":           "Churn",
}


def _format_model_name(domain: str, version: str) -> str:
    label = _DOMAIN_LABELS.get(domain, domain.replace("_", " ").title().replace(" ", ""))
    ver = (version or "N/A").replace("xgboost_", "v")
    return f"{label}_{ver}"


def _format_version_tag(version: str) -> str:
    import re
    m = re.search(r"v?(\d+)$", version or "", re.I)
    if m:
        n = int(m.group(1))
        return f"{n // 10}.{n % 10}"
    return version or "N/A"


def _provenance_from_prediction(pred: dict[str, Any], value: str) -> dict[str, Any]:
    """Build a provenance envelope from a PredictionService + ValidationService result."""
    val = pred.get("validation") or {}
    domain = pred.get("domain") or "unknown"
    mv = pred.get("model_version") or "N/A"
    return {
        "value":         value,
        "source":        pred.get("source") or "prediction_service",
        "model_name":    _format_model_name(domain, mv),
        "model_version": _format_version_tag(mv),
        "validated":     val.get("validated") if pred else None,
        "confidence":    val.get("confidence", pred.get("confidence")),
        "generated_at":  pred.get("timestamp") or val.get("validated_at"),
    }


_ML_SOURCES = frozenset({
    "XGBoost",
    "Prophet",
    "Ensemble (XGBoost + Prophet)",
    "Ensemble",
})


def _is_ml_source(source: str | None) -> bool:
    s = (source or "").strip()
    if s in _ML_SOURCES:
        return True
    low = s.lower()
    return "xgboost" in low or "prophet" in low or "ensemble" in low


def _merge_drivers(primary: list[str], secondary: list[str], limit: int = 5) -> list[str]:
    merged: list[str] = []
    for d in primary + secondary:
        d = (d or "").strip()
        if d and d not in merged:
            merged.append(d)
        if len(merged) >= limit:
            break
    return merged


def _attach_insight_provenance(
    insights: list[dict[str, Any]],
    domain_predictions: dict[str, Any],
) -> list[dict[str, Any]]:
    for ins in insights:
        ptype = ins.get("prediction_type") or ""
        dom = _INSIGHT_DOMAIN_MAP.get(ptype)
        pred = domain_predictions.get(dom) if dom else {}
        prob = ins.get("probability_pct") or round((ins.get("confidence") or 0) * 100)

        origin = ins.get("forecast_origin") or "heuristic"
        pred_source = (pred or {}).get("source") or ""
        wants_ml = origin == "ml" or str(ins.get("id", "")).startswith("cong-forecast-")
        is_ml = wants_ml and bool(pred) and _is_ml_source(pred_source)

        if is_ml:
            val = pred.get("validation") or {}
            conf_pct = val.get("confidence") or pred.get("confidence") or round((ins.get("confidence") or 0) * 100)
            methodology = pred_source
            prediction_source = "prediction_service"
            top_drivers = _merge_drivers(
                list(ins.get("drivers") or []),
                list(pred.get("drivers") or []),
            )
        else:
            is_ml = False
            methodology = "Telemetry Rule Engine"
            prediction_source = "Telemetry Escalation Engine"
            conf_pct = round((ins.get("confidence") or 0) * 100)
            top_drivers = list(ins.get("drivers") or [])[:5]

        ins["forecast_metadata"] = {
            "prediction_source":  prediction_source,
            "forecast_methodology": methodology,
            "is_ml":              is_ml,
            "confidence_pct":     int(conf_pct),
            "top_drivers":        top_drivers,
        }
        ins["generated_at"] = (
            ins.get("generated_at")
            or (pred.get("timestamp") if is_ml else None)
            or datetime.now(timezone.utc).isoformat()
        )

        if is_ml:
            ins["provenance"] = _provenance_from_prediction(pred, f"{prob}%")
        else:
            ins["provenance"] = {
                "value":         f"{prob}%",
                "source":        prediction_source,
                "model_name":    "TelemetryRuleEngine",
                "model_version": "escalation_v1",
                "validated":     None,
                "confidence":    int(conf_pct),
                "generated_at":  ins.get("timestamp"),
            }
    return insights


def _attach_business_sim_provenance(
    sim: dict[str, Any],
    executive: dict[str, Any],
    domain_predictions: dict[str, Any],
) -> dict[str, Any]:
    domains = executive.get("contributing_domains") or []
    all_valid = all(d.get("validated") for d in domains) if domains else None
    sim["provenance"] = {
        "value":         f"{round(float(sim.get('model_confidence') or 0) * 100)}%",
        "source":        executive.get("source") or "prediction_service",
        "model_name":    "BusinessImpactSimulator",
        "model_version": "ensemble",
        "validated":     all_valid,
        "confidence":    round(float(sim.get("model_confidence") or 0) * 100),
        "generated_at":  executive.get("timestamp"),
    }
    return sim


def _fetch_domain_predictions(operator_id: str = "default") -> dict[str, Any]:
    """
    Call PredictionService for all five BI domains and validate each result.
    Returns a dict keyed by domain with full prediction + validation envelope.
    All errors are silently caught so the command center snapshot never fails.
    """
    from app.services.prediction_service import get_prediction_service
    from app.services.validation_service import get_validation_service

    svc = get_prediction_service()
    val = get_validation_service()
    result: dict[str, Any] = {}

    # ── Churn: highest-risk subscriber ────────────────────────────────── #
    try:
        from app.models.churn_ml_models import SubscriberChurnScore
        row = (
            SubscriberChurnScore.query
            .filter_by(operator_id=operator_id)
            .order_by(SubscriberChurnScore.churn_probability.desc())
            .first()
        )
        sub_id = row.subscriber_id if row else None
        if not sub_id:
            cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
            sub_id = cdr.caller_number if cdr else None
        if sub_id:
            pred = svc.predict_churn(sub_id, operator_id)
            pred["entity"] = {"subscriber_id": sub_id}
        else:
            pred = _domain_unavailable("churn")
    except Exception:
        logger.exception("%s churn prediction failed", _LOG_CC)
        pred = _domain_unavailable("churn")
    pred["validation"] = val.validate(pred, domain="churn")
    result["churn"] = pred

    # ── Fraud: most recent CDR ─────────────────────────────────────────── #
    try:
        cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
        if cdr:
            features = {
                "callee_number":    getattr(cdr, "callee_number", "") or "",
                "duration":         float(getattr(cdr, "duration_seconds", 0) or 0),
                "billing_amount":   float(getattr(cdr, "billing_amount", 0) or 0),
                "signal_strength":  float(getattr(cdr, "signal_strength", -70) or -70),
                "is_international": bool(getattr(cdr, "is_international", False)),
                "call_type":        getattr(cdr, "call_type", "voice") or "voice",
            }
            caller = getattr(cdr, "caller_number", "unknown") or "unknown"
            pred = svc.predict_fraud(features, caller, operator_id)
            pred["entity"] = {"caller": caller}
        else:
            pred = _domain_unavailable("fraud")
    except Exception:
        logger.exception("%s fraud prediction failed", _LOG_CC)
        pred = _domain_unavailable("fraud")
    pred["validation"] = val.validate(pred, domain="fraud")
    result["fraud"] = pred

    # ── Congestion: most congested tower ──────────────────────────────── #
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
            nm = (NetworkMetric.query
                  .order_by(NetworkMetric.timestamp.desc()).first())
            tower_id = nm.cell_tower_id if nm else None
        if tower_id:
            pred = svc.predict_congestion(tower_id, operator_id)
            pred["entity"] = {"tower_id": tower_id}
        else:
            pred = _domain_unavailable("congestion")
    except Exception:
        logger.exception("%s congestion prediction failed", _LOG_CC)
        pred = _domain_unavailable("congestion")
    pred["validation"] = val.validate(pred, domain="congestion")
    result["congestion"] = pred

    # ── Revenue Leakage: most recent CDR ──────────────────────────────── #
    try:
        cdr = CDRRecord.query.order_by(CDRRecord.id.desc()).first()
        if cdr:
            features = {
                "call_type":        getattr(cdr, "call_type", "voice") or "voice",
                "duration":         float(getattr(cdr, "duration_seconds", 0) or 0),
                "billing_amount":   float(getattr(cdr, "billing_amount", 0) or 0),
                "data_usage_mb":    float(getattr(cdr, "data_usage_mb", 0) or 0),
                "is_international": bool(getattr(cdr, "is_international", False)),
                "status":           getattr(cdr, "status", "completed") or "completed",
            }
            caller = getattr(cdr, "caller_number", "unknown") or "unknown"
            pred = svc.predict_revenue_leakage(features, caller, operator_id)
            pred["entity"] = {"caller": caller}
        else:
            pred = _domain_unavailable("revenue_leakage")
    except Exception:
        logger.exception("%s revenue_leakage prediction failed", _LOG_CC)
        pred = _domain_unavailable("revenue_leakage")
    pred["validation"] = val.validate(pred, domain="revenue_leakage")
    result["revenue_leakage"] = pred

    # ── Tower Failure: tower with worst drop rate ──────────────────────── #
    try:
        nm = (NetworkMetric.query
              .order_by(NetworkMetric.dropped_call_rate.desc())
              .first())
        tower_id = nm.cell_tower_id if nm else None
        if tower_id:
            metrics_data: dict[str, Any] = {
                "signal_strength_dbm": float(nm.avg_signal_strength or -70),
                "drop_rate":           float(nm.dropped_call_rate or 0),
            }
            pred = svc.predict_tower_failure(tower_id, operator_id, metrics_data)
            pred["entity"] = {"tower_id": tower_id}
        else:
            pred = _domain_unavailable("tower_failure")
    except Exception:
        logger.exception("%s tower_failure prediction failed", _LOG_CC)
        pred = _domain_unavailable("tower_failure")
    pred["validation"] = val.validate(pred, domain="tower_failure")
    result["tower_failure"] = pred

    logger.info(
        "%s domain_predictions fetched — statuses: %s",
        _LOG_CC,
        {k: v.get("status", "?") for k, v in result.items()},
    )
    return result


def _zone_for_tower(tower_id: str | None) -> str:
    if not tower_id:
        return ZONE_NAMES[0]
    s = sum(ord(c) for c in tower_id)
    return ZONE_NAMES[s % len(ZONE_NAMES)]


def _severity_rank(sev: str) -> int:
    return SEVERITY_ORDER.get((sev or "").lower(), 0)


def _tower_from_alert(alert: Alert) -> str | None:
    meta = alert.metadata_json or {}
    return meta.get("cell_tower_id") or meta.get("tower_id")


def _collect_dashboard_metrics() -> dict[str, Any]:
    total_cdr = CDRRecord.query.count()
    total_analyses = AgentResult.query.filter_by(status="completed").count()
    avg_risk = (
        db.session.query(func.avg(AgentResult.risk_score))
        .filter_by(status="completed")
        .scalar()
        or 0
    )
    avg_quality = db.session.query(func.avg(CDRRecord.call_quality_score)).scalar() or 0
    active_alerts = Alert.query.filter_by(is_resolved=False).count()
    critical_alerts = Alert.query.filter_by(severity="critical", is_resolved=False).count()
    dropped = CDRRecord.query.filter_by(status="dropped").count()
    failed = CDRRecord.query.filter_by(status="failed").count()
    drop_rate = ((dropped + failed) / total_cdr * 100) if total_cdr else 0

    risk_by_agent: dict[str, float] = {}
    for agent_type in [
        "fraud_detection",
        "network_anomaly",
        "revenue_leakage",
        "qos_monitor",
        "churn_prediction",
    ]:
        avg = (
            db.session.query(func.avg(AgentResult.risk_score))
            .filter_by(agent_type=agent_type, status="completed")
            .scalar()
            or 0
        )
        risk_by_agent[agent_type] = round(float(avg), 1)

    return {
        "total_records": total_cdr,
        "total_analyses": total_analyses,
        "avg_risk_score": round(float(avg_risk), 1),
        "avg_quality_score": round(float(avg_quality), 2),
        "active_alerts": active_alerts,
        "critical_alerts": critical_alerts,
        "drop_rate": round(drop_rate, 2),
        "risk_by_agent": risk_by_agent,
    }


def _tower_health_rows() -> list[dict[str, Any]]:
    towers = (
        db.session.query(
            NetworkMetric.cell_tower_id,
            func.avg(NetworkMetric.avg_signal_strength).label("signal"),
            func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
            func.avg(NetworkMetric.avg_latency_ms).label("latency"),
            func.avg(NetworkMetric.active_connections).label("connections"),
            func.avg(NetworkMetric.avg_call_quality).label("quality"),
        )
        .group_by(NetworkMetric.cell_tower_id)
        .all()
    )
    out = []
    for t in towers:
        health = "healthy"
        if t.signal < -95 or t.drop_rate > 0.10 or (t.quality or 0) < 2.0:
            health = "critical"
        elif t.signal < -85 or t.drop_rate > 0.06 or (t.quality or 0) < 3.0:
            health = "warning"
        out.append({
            "tower_id": t.cell_tower_id,
            "avg_signal": round(float(t.signal or 0), 1),
            "drop_rate": round(float(t.drop_rate or 0) * 100, 2),
            "health": health,
            "quality": round(float(t.quality or 0), 2),
        })
    out.sort(key=lambda x: (0 if x["health"] == "critical" else 1 if x["health"] == "warning" else 2, x["avg_signal"]))
    return out


def _derive_trend_from_predictions(
    domain_predictions: dict[str, Any],
    domain_score: float,
) -> str:
    """
    Derive operational trend exclusively from current ML-domain prediction
    risk levels and the weighted domain_score.

    Replaces the former _period_avg_risk() which averaged AgentResult.risk_score
    (an agent-internal heuristic column) — a separate truth source from
    prediction_service probabilities.

    Trend semantics:
      "critical escalation" — domain_score >= 60 OR three or more domains at HIGH/CRITICAL
      "improving"           — domain_score < 20 AND no domain at HIGH/CRITICAL
      "stable"              — everything else
    """
    high_domains = sum(
        1 for dom in _DOMAIN_WEIGHTS
        if (domain_predictions.get(dom) or {}).get("risk_level", "").upper()
        in ("HIGH", "CRITICAL")
    )
    if domain_score >= 60 or high_domains >= 3:
        return "critical escalation"
    if domain_score < 20 and high_domains == 0:
        return "improving"
    return "stable"


def _impacted_subscribers_estimate(hours: int = 24) -> int:
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    q = (
        db.session.query(func.count(func.distinct(CDRRecord.caller_number)))
        .join(AgentResult, AgentResult.cdr_id == CDRRecord.id)
        .filter(
            AgentResult.status == "completed",
            AgentResult.risk_score >= 45,
            AgentResult.created_at >= cutoff,
        )
        .scalar()
    )
    return int(q or 0)


def _open_tickets_count() -> int:
    # Count tickets not yet resolved or closed — consistent with NOC scorecard definition
    return Ticket.query.filter(Ticket.status.notin_(["resolved", "closed"])).count()


def _build_incident_intelligence(
    alerts: list[Alert],
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    domain_predictions: dict[str, Any],
) -> list[dict[str, Any]]:
    """Prioritized, executive-style incident lines derived from live data."""
    items: list[dict[str, Any]] = []

    for a in alerts[:25]:
        agent_label = AGENT_DISPLAY.get(a.agent_type, a.agent_type.replace("_", " ").title())
        tower = _tower_from_alert(a)
        zone = _zone_for_tower(tower)
        rank = _severity_rank(a.severity) * 10

        if a.agent_type == "network_anomaly" and _severity_rank(a.severity) >= 3:
            text = (
                f"⚠ RAN instability pattern flagged by {agent_label} — {zone.replace('telecom cluster', 'cluster')} "
                f"shows elevated anomaly signature aligned with transport stress."
            )
        elif a.agent_type == "qos_monitor" and _severity_rank(a.severity) >= 2:
            text = (
                f"⚠ QoS degradation risk detected — packet-loss amplification and latency tail growth "
                f"suggest SLA breach pressure in {zone}."
            )
        elif a.agent_type == "churn_prediction":
            text = (
                f"⚠ Premium subscriber churn probability rising — {agent_label} signals weakening "
                f"engagement in {zone}; retention play recommended within SLA window."
            )
        elif a.agent_type == "fraud_detection":
            text = (
                f"⚠ High-velocity usage anomaly consistent with bypass or SIM-box activity — "
                f"{agent_label} correlation targets {zone}."
            )
        elif a.agent_type == "revenue_leakage":
            text = (
                f"⚠ Revenue leakage trajectory detected — rating/charging drift in {zone} "
                f"may inflate write-off exposure if uncorrected."
            )
        elif a.agent_type == "timeseries_analyzer":
            text = (
                f"⚠ SLA metrics diverging from contracted baseline — time-series engine flags "
                f"structural deterioration vs. last operational review."
            )
        else:
            text = f"⚠ {agent_label}: {a.title} — operational review advised ({zone})."

        _AGENT_TO_ACTION = {
            "fraud_detection":     "block_sim",
            "network_anomaly":     "reroute_traffic",
            "revenue_leakage":     "hold_billing",
            "qos_monitor":         "schedule_maintenance",
            "churn_prediction":    "offer_retention",
            "timeseries_analyzer": "escalate_priority",
        }
        items.append({
            "id": f"alert-{a.id}",
            "severity": a.severity,
            "agent_type": a.agent_type,
            "message": text,
            "source_alert_id": a.id,
            "priority_score": rank + min(5, len(a.title) % 3),
            "timestamp": a.created_at.isoformat() if a.created_at else None,
            "recommended_action_type": _AGENT_TO_ACTION.get(a.agent_type, "escalate_priority"),
        })

    # Cross-module synthesis — thresholds derived from prediction_service probabilities
    d = domain_predictions
    _congestion_prob = float((d.get("congestion") or {}).get("probability", 0.0))
    _churn_prob      = float((d.get("churn")      or {}).get("probability", 0.0))
    _tower_prob      = float((d.get("tower_failure") or {}).get("probability", 0.0))
    rb = metrics.get("risk_by_agent") or {}  # kept for QoS (no ML domain for QoS yet)

    if _congestion_prob >= 0.35 and rb.get("qos_monitor", 0) >= 30:
        items.append({
            "id": "corr-nqos",
            "severity": "high",
            "agent_type": "correlation",
            "message": (
                f"⚠ Correlated escalation: Congestion model ({int(_congestion_prob * 100)}% probability) "
                "and QoS monitors are both elevated — "
                "backhaul saturation likely; treat as unified RAN transport incident."
            ),
            "source_alert_id": None,
            "priority_score": 38,
            "timestamp": datetime.utcnow().isoformat(),
        })
    if _churn_prob >= 0.40 and metrics.get("avg_quality_score", 5) < 3.2:
        items.append({
            "id": "corr-churn-qos",
            "severity": "high",
            "agent_type": "correlation",
            "message": (
                f"⚠ Churn risk compounding with sub-par call quality — "
                f"ML churn model signals {int(_churn_prob * 100)}% probability; "
                "ARPU erosion in zones under QoS pressure."
            ),
            "source_alert_id": None,
            "priority_score": 37,
            "timestamp": datetime.utcnow().isoformat(),
        })

    crit_towers = [t for t in tower_rows if t["health"] == "critical"]
    if crit_towers:
        tid = crit_towers[0]["tower_id"]
        items.append({
            "id": f"tower-{tid}",
            "severity": "critical",
            "agent_type": "network_metric",
            "message": (
                f"⚠ Congestion escalation risk — cell {tid} in {_zone_for_tower(tid)} "
                f"enters critical health (QoS / drop profile)."
            ),
            "source_alert_id": None,
            "priority_score": 42,
            "timestamp": datetime.utcnow().isoformat(),
        })

    if metrics.get("critical_alerts", 0) >= 3:
        items.append({
            "id": "exec-critical-count",
            "severity": "critical",
            "agent_type": "executive",
            "message": (
                f"⚠ Multiple critical incidents open ({metrics['critical_alerts']}) — "
                "NOC bridge and vendor escalation recommended for leadership visibility."
            ),
            "source_alert_id": None,
            "priority_score": 45,
            "timestamp": datetime.utcnow().isoformat(),
        })

    # De-duplicate by message text
    seen: set[str] = set()
    unique = []
    for it in sorted(items, key=lambda x: -x["priority_score"]):
        key = it["message"][:120]
        if key in seen:
            continue
        seen.add(key)
        unique.append(it)

    return unique[:12]


def _executive_risk(
    tower_rows: list[dict[str, Any]],
    sla_penalty: float,
    open_tickets: int,
    impacted: int,
    domain_predictions: dict[str, Any],
) -> dict[str, Any]:
    """
    Build the executive risk summary using prediction_service as the sole
    truth source.

    Removed:
      - ``metrics`` parameter (alert/ticket counts no longer blended into score)
      - ``alert_pressure`` supplement (70/30 split eliminated)
      - ``crit >= N`` severity conditions (alert count no longer drives severity)
      - ``trend`` parameter (now derived internally from domain predictions)

    Added:
      - ``contributing_domains``  — per-domain breakdown with probability,
                                    weight, contribution, source, confidence,
                                    model_version, and validation status
      - ``confidence``            — weighted average of domain prediction
                                    confidences (same domain weights as score)
      - ``timestamp``             — UTC ISO-8601 of when this was computed
      - ``source``                — always "prediction_service"
    """
    d = domain_predictions

    # ── Per-domain probability, confidence, metadata ──────────────────── #
    probs: dict[str, float] = {}
    confs: dict[str, float] = {}
    for dom in _DOMAIN_WEIGHTS:
        pred       = d.get(dom) or {}
        probs[dom] = float(pred.get("probability", 0.0))
        confs[dom] = float(pred.get("confidence", 0)) / 100.0

    # ── Weighted domain score — prediction_service only, 0-100 ─────────── #
    domain_score = sum(probs[dom] * _DOMAIN_WEIGHTS[dom] * 100 for dom in _DOMAIN_WEIGHTS)
    operational  = min(100, round(domain_score, 1))

    # ── Trend derived from prediction risk levels ──────────────────────── #
    trend = _derive_trend_from_predictions(d, domain_score)

    # ── Weighted confidence across all domains ─────────────────────────── #
    exec_confidence = int(round(
        sum(confs[dom] * _DOMAIN_WEIGHTS[dom] for dom in _DOMAIN_WEIGHTS) * 100
    ))

    # ── Per-domain contribution breakdown (for UI + audit) ─────────────── #
    contributing_domains = [
        {
            "domain":        dom,
            "probability":   round(probs[dom], 4),
            "weight":        _DOMAIN_WEIGHTS[dom],
            "contribution":  round(probs[dom] * _DOMAIN_WEIGHTS[dom] * 100, 1),
            "risk_level":    (d.get(dom) or {}).get("risk_level",    "LOW"),
            "source":        (d.get(dom) or {}).get("source",        "Unavailable"),
            "confidence":    (d.get(dom) or {}).get("confidence",    0),
            "model_version": (d.get(dom) or {}).get("model_version", "N/A"),
            "validated":     ((d.get(dom) or {}).get("validation") or {}).get("validated", False),
        }
        for dom in _DOMAIN_WEIGHTS          # ordered by weight (fraud → churn)
    ]

    # ── Churn exposure driven by churn probability ──────────────────────── #
    churn_exposure_pct = min(35, round(probs["churn"] * 35, 1))

    # ── Degraded tower zones ────────────────────────────────────────────── #
    deg_zones = [
        {
            "tower_id": t["tower_id"],
            "health":   t["health"],
            "zone":     _zone_for_tower(t["tower_id"]),
        }
        for t in tower_rows if t["health"] != "healthy"
    ][:8]

    # ── Severity — pure prediction-score thresholds ─────────────────────── #
    sev = "moderate"
    if operational >= 75:
        sev = "severe"
    elif operational >= 55:
        sev = "elevated"
    elif operational < 35 and trend == "improving":
        sev = "controlled"

    from app.services.revenue_exposure_estimate import build_revenue_exposure_estimate

    revenue_exposure_estimate = build_revenue_exposure_estimate(
        impacted,
        churn_exposure_pct,
        projection_window_hours=24.0,
        label="Estimated Revenue at Risk",
    )

    return {
        # Core executive risk
        "operational_risk_score":       operational,
        "business_impact_severity":     sev,
        "trend":                        trend,
        # Provenance
        "source":                       "prediction_service",
        "confidence":                   exec_confidence,
        "timestamp":                    datetime.now(timezone.utc).isoformat(),
        # Domain breakdown
        "contributing_domains":         contributing_domains,
        # Business context
        "estimated_churn_exposure_pct": churn_exposure_pct,
        "impacted_subscribers":         impacted,
        "sla_penalty_exposure":         round(float(sla_penalty), 0),
        "open_incident_tickets":        open_tickets,
        "service_degradation_zones":    deg_zones,
        "revenue_exposure_estimate":    revenue_exposure_estimate,
    }


def build_command_center_snapshot(operator_id: str = "default") -> dict[str, Any]:
    from app.services.sla_service import generate_sla_report, compute_sla_penalty

    # ── All BI predictions via PredictionService (validated) ─────────── #
    domain_predictions = _fetch_domain_predictions(operator_id)

    metrics = _collect_dashboard_metrics()
    tower_rows = _tower_health_rows()
    sla = generate_sla_report()
    # Realistic financial penalty (enterprise CSSR + consumer MOS credits, INR)
    penalty_breakdown = compute_sla_penalty(hours=1)
    sla_penalty = float(penalty_breakdown.get("total_penalty_inr") or 0)

    now = datetime.now(timezone.utc)

    alerts = (
        Alert.query.filter_by(is_resolved=False)
        .order_by(Alert.created_at.desc())
        .limit(40)
        .all()
    )

    impacted = _impacted_subscribers_estimate(24)
    open_tickets = _open_tickets_count()

    incidents_raw = _build_incident_intelligence(alerts, metrics, tower_rows, domain_predictions)
    executive = _executive_risk(tower_rows, sla_penalty, open_tickets, impacted, domain_predictions)
    vel = alert_escalation_metrics()
    churn_v = churn_risk_velocity()
    qos_v = qos_risk_velocity()
    sla_compliance = sla.get("overall_compliance")
    if sla_compliance is not None:
        try:
            sla_compliance = float(sla_compliance)
        except (TypeError, ValueError):
            sla_compliance = None

    incidents = enrich_incidents_autonomous_priority(
        incidents_raw,
        metrics,
        tower_rows,
        open_tickets,
        sla_compliance,
        vel,
    )
    multi_agent = build_multi_agent_orchestration_payload(
        metrics,
        tower_rows,
        alerts,
        sla,
        executive,
        churn_v,
        qos_v,
        vel,
        open_tickets,
    )
    states_by_id = {a["id"]: a for a in multi_agent["agents"]}
    incidents = apply_negotiation_to_incidents(incidents, states_by_id, metrics, sla)
    predictive = build_predictive_escalation_insights(
        metrics,
        tower_rows,
        alerts,
        open_tickets,
        sla,
        vel,
        churn_v,
        qos_v,
    )
    actions = build_recovery_strategy_actions(metrics, tower_rows, alerts, predictive)
    business_sim = build_business_impact_simulation(
        metrics,
        executive,
        sla,
        open_tickets,
        vel,
        horizon_hours=2.0,
    )
    predictive = _attach_insight_provenance(predictive, domain_predictions)
    business_sim = _attach_business_sim_provenance(business_sim, executive, domain_predictions)
    timeline = build_operations_timeline(alerts, predictive, actions, metrics)

    from app.services.validation_service import get_validation_service
    validation_status = get_validation_service().build_command_center_validation_status(
        domain_predictions=domain_predictions,
        predictive_insights=predictive,
        multi_agent_orchestration=multi_agent,
        business_impact_simulation=business_sim,
        executive_risk=executive,
        generated_at=now.isoformat(),
    )

    return {
        "generated_at": now.isoformat(),
        "metrics_summary": metrics,
        "domain_predictions": domain_predictions,
        "validation_status": validation_status,
        "incident_intelligence": incidents,
        "executive_risk": executive,
        "recommended_actions": actions,
        "predictive_insights": predictive,
        "business_impact_simulation": business_sim,
        "operations_timeline": timeline,
        "multi_agent_orchestration": multi_agent,
        "sla_headline": {
            "overall_compliance": sla.get("overall_compliance"),
            "non_compliant_towers": sla.get("non_compliant_count"),
            "estimated_penalty": penalty_breakdown.get("total_penalty_inr"),
            "estimated_penalty_formatted": penalty_breakdown.get("formatted"),
            "enterprise_penalty_inr": penalty_breakdown.get("enterprise_penalty_inr"),
            "enterprise_towers_at_risk": penalty_breakdown.get("enterprise_towers_at_risk"),
            "consumer_penalty_inr": penalty_breakdown.get("consumer_penalty_inr"),
            "consumer_subscribers_affected": penalty_breakdown.get("consumer_subscribers_affected"),
            "top_offending_towers": penalty_breakdown.get("top_offending_towers", []),
        },
    }
