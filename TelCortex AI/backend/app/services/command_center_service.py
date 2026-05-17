"""
AI Command Center — correlates alerts, agents, SLA, tickets, and network metrics
into unified operational intelligence for executive and NOC-style consumption.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta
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


def _period_avg_risk(start: datetime, end: datetime) -> float:
    v = (
        db.session.query(func.avg(AgentResult.risk_score))
        .filter(
            AgentResult.status == "completed",
            AgentResult.created_at >= start,
            AgentResult.created_at < end,
        )
        .scalar()
    )
    return round(float(v or 0), 1)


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

    # Cross-module synthesis from metrics (not only alert-backed)
    rb = metrics.get("risk_by_agent") or {}
    if rb.get("network_anomaly", 0) >= 35 and rb.get("qos_monitor", 0) >= 30:
        items.append({
            "id": "corr-nqos",
            "severity": "high",
            "agent_type": "correlation",
            "message": (
                "⚠ Correlated escalation: Network Anomaly and QoS monitors are both elevated — "
                "congestion or backhaul saturation likely; treat as unified RAN transport incident."
            ),
            "source_alert_id": None,
            "priority_score": 38,
            "timestamp": datetime.utcnow().isoformat(),
        })
    if rb.get("churn_prediction", 0) >= 40 and metrics.get("avg_quality_score", 5) < 3.2:
        items.append({
            "id": "corr-churn-qos",
            "severity": "high",
            "agent_type": "correlation",
            "message": (
                "⚠ Churn risk compounding with sub-par call quality — executive exposure: "
                "ARPU erosion in zones already under QoS pressure."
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
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    sla_penalty: float,
    open_tickets: int,
    impacted: int,
    trend: str,
) -> dict[str, Any]:
    avg_risk = metrics.get("avg_risk_score", 0) or 0
    active = metrics.get("active_alerts", 0) or 0
    crit = metrics.get("critical_alerts", 0) or 0
    churn_risk = metrics.get("risk_by_agent", {}).get("churn_prediction", 0) or 0

    operational = min(100, round(avg_risk * 0.45 + min(active, 20) * 2 + crit * 5 + open_tickets * 1.2, 1))
    churn_exposure_pct = min(35, round(churn_risk * 0.28 + (100 - metrics.get("avg_quality_score", 5) * 20) * 0.15, 1))

    deg_zones = [
        {"tower_id": t["tower_id"], "health": t["health"], "zone": _zone_for_tower(t["tower_id"])}
        for t in tower_rows if t["health"] != "healthy"
    ][:8]

    sev = "moderate"
    if operational >= 75 or crit >= 4:
        sev = "severe"
    elif operational >= 55 or crit >= 2:
        sev = "elevated"
    elif operational < 35 and trend == "improving":
        sev = "controlled"

    return {
        "operational_risk_score": operational,
        "business_impact_severity": sev,
        "trend": trend,
        "estimated_churn_exposure_pct": churn_exposure_pct,
        "impacted_subscribers": impacted,
        "sla_penalty_exposure": round(float(sla_penalty), 0),
        "open_incident_tickets": open_tickets,
        "service_degradation_zones": deg_zones,
    }


def build_command_center_snapshot() -> dict[str, Any]:
    from app.services.sla_service import generate_sla_report, compute_sla_penalty

    metrics = _collect_dashboard_metrics()
    tower_rows = _tower_health_rows()
    sla = generate_sla_report()
    # Realistic financial penalty (enterprise CSSR + consumer MOS credits, INR)
    penalty_breakdown = compute_sla_penalty(hours=1)
    sla_penalty = float(penalty_breakdown.get("total_penalty_inr") or 0)

    now = datetime.utcnow()
    current_risk = _period_avg_risk(now - timedelta(hours=6), now)
    prev_risk = _period_avg_risk(now - timedelta(hours=12), now - timedelta(hours=6))
    if current_risk > prev_risk + 2:
        trend = "critical escalation"
    elif current_risk > prev_risk + 0.5:
        trend = "stable"
    elif current_risk < prev_risk - 1:
        trend = "improving"
    else:
        trend = "stable"

    alerts = (
        Alert.query.filter_by(is_resolved=False)
        .order_by(Alert.created_at.desc())
        .limit(40)
        .all()
    )

    impacted = _impacted_subscribers_estimate(24)
    open_tickets = _open_tickets_count()

    incidents_raw = _build_incident_intelligence(alerts, metrics, tower_rows)
    executive = _executive_risk(metrics, tower_rows, sla_penalty, open_tickets, impacted, trend)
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
    timeline = build_operations_timeline(alerts, predictive, actions, metrics)

    return {
        "generated_at": now.isoformat() + "Z",
        "metrics_summary": metrics,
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
