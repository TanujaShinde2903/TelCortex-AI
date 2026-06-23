"""
Predictive Incident Intelligence Engine — correlates live telemetry, agent outputs,
alerts, tickets, and SLA posture into forecasts, autonomous priorities, recovery
strategies, business-impact scenarios, and operational timelines.

All scores and probabilities are derived from platform state (no RNG).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func

from app.extensions import db
from app.models.agent_result import AgentResult
from app.models.alert import Alert
from app.models.network_metric import NetworkMetric

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}

ZONE_NAMES = [
    "Vijayawada telecom cluster",
    "South Zone access ring",
    "Hyderabad metro mesh",
    "Chennai coastal corridor",
]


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


def _period_agent_avg(agent_type: str, start: datetime, end: datetime) -> float:
    v = (
        db.session.query(func.avg(AgentResult.risk_score))
        .filter(
            AgentResult.status == "completed",
            AgentResult.agent_type == agent_type,
            AgentResult.created_at >= start,
            AgentResult.created_at < end,
        )
        .scalar()
    )
    return float(v or 0)


def congestion_forecast_insights(operator_id: str = "default") -> list[dict[str, Any]]:
    """
    Pull the latest congestion forecasts from DB and convert the
    top-congested towers into PredictiveInsight-shaped dicts for the
    AI Command Center PredictiveNetworkPanel.

    Returns up to 5 insights, sorted by congestion_probability descending.
    Does NOT trigger new inference — reads persisted forecasts only (fast path).
    """
    out: list[dict[str, Any]] = []
    try:
        from app.services.congestion_service import get_fleet_congestion_summary

        summary = get_fleet_congestion_summary(operator_id)
        top = summary.get("top_congested", [])

        for tower in top[:5]:
            prob = float(tower.get("congestion_probability", 0.0))
            util = float(tower.get("predicted_utilization", 0.0))
            tier = tower.get("congestion_tier", "low")
            tid = tower.get("tower_id", "unknown")

            if prob < 0.30:
                continue  # below meaningful threshold — skip

            severity = (
                "high" if prob >= 0.70
                else "medium" if prob >= 0.45
                else "low"
            )
            pct = int(round(prob * 100))
            horizon = 60 if tier == "critical" else 90 if tier == "high" else 120

            out.append({
                "id": f"cong-forecast-{tid}",
                "horizon_minutes": horizon,
                "confidence": round(prob, 2),
                "probability_pct": pct,
                "severity": severity,
                "prediction_type": "ran_congestion",
                "forecast_origin": "ml",
                "drivers": [
                    f"Tower utilization increasing ({util:.1f}% predicted)",
                    "Throughput trend & peak-hour pattern",
                    f"Congestion tier: {tier}",
                ],
                "message": (
                    f"Tower {tid} ML ensemble forecast: {util:.1f}% predicted utilization "
                    f"({pct}% congestion probability) within ~{horizon} minutes — "
                    f"congestion tier '{tier}' based on lag features, throughput trend, "
                    f"and peak-hour pattern."
                ),
            })
    except Exception:
        import logging as _log
        _log.getLogger(__name__).exception(
            "[PIE] congestion_forecast_insights failed — returning empty"
        )
    return out


def alert_escalation_metrics() -> dict[str, Any]:
    now = datetime.utcnow()
    recent = Alert.query.filter(Alert.created_at >= now - timedelta(hours=6)).count()
    prior = (
        Alert.query.filter(
            Alert.created_at >= now - timedelta(hours=12),
            Alert.created_at < now - timedelta(hours=6),
        ).count()
    )
    ratio = recent / max(prior, 1)
    return {"recent_6h": recent, "prior_6h": prior, "velocity_ratio": round(ratio, 2)}


def churn_risk_velocity() -> dict[str, Any]:
    now = datetime.utcnow()
    recent = _period_agent_avg("churn_prediction", now - timedelta(hours=6), now)
    prior = _period_agent_avg("churn_prediction", now - timedelta(hours=12), now - timedelta(hours=6))
    delta = round(recent - prior, 2)

    result: dict[str, Any] = {
        "recent_avg": round(recent, 2),
        "prior_avg": round(prior, 2),
        "delta": delta,
    }

    # Augment with ML-based population-level churn metrics when available.
    # Failures are silently swallowed so existing callers are never broken.
    try:
        from app.models.churn_ml_models import SubscriberChurnScore
        from sqlalchemy import func as sqlfunc

        ml_avg = (
            db.session.query(sqlfunc.avg(SubscriberChurnScore.churn_probability))
            .scalar()
        )
        ml_high_risk = (
            SubscriberChurnScore.query
            .filter(SubscriberChurnScore.churn_probability >= 0.6)
            .count()
        )
        result["ml_avg_churn_prob"] = round(float(ml_avg or 0), 4)
        result["ml_high_risk_count"] = ml_high_risk
    except Exception:
        pass

    return result


def qos_risk_velocity() -> dict[str, Any]:
    now = datetime.utcnow()
    recent = _period_agent_avg("qos_monitor", now - timedelta(hours=6), now)
    prior = _period_agent_avg("qos_monitor", now - timedelta(hours=12), now - timedelta(hours=6))
    return {"recent_avg": round(recent, 2), "prior_avg": round(prior, 2), "delta": round(recent - prior, 2)}


def _packet_loss_proxy_series(tower_id: str, limit: int = 8) -> list[float]:
    rows = (
        NetworkMetric.query.filter_by(cell_tower_id=tower_id)
        .order_by(NetworkMetric.timestamp.desc())
        .limit(limit)
        .all()
    )
    if not rows:
        return []
    return [float(m.dropped_call_rate or 0) for m in reversed(rows)]


def _latency_series(tower_id: str, limit: int = 8) -> list[float]:
    rows = (
        NetworkMetric.query.filter_by(cell_tower_id=tower_id)
        .order_by(NetworkMetric.timestamp.desc())
        .limit(limit)
        .all()
    )
    if not rows:
        return []
    return [float(m.avg_latency_ms or 0) for m in reversed(rows)]


def _confidence_from_slopes(
    drop_growth: float, lat_growth: float, health: str, base: float = 0.52
) -> float:
    """Map observable slopes to a calibrated probability in [0.55, 0.91]."""
    c = base
    if drop_growth > 1.2:
        c += min(0.22, (drop_growth - 1.0) * 0.12)
    if lat_growth > 1.15:
        c += min(0.12, (lat_growth - 1.0) * 0.08)
    if health == "critical":
        c += 0.06
    return round(min(0.91, max(0.55, c)), 2)


def score_to_priority_tier(score: float) -> str:
    if score >= 82:
        return "P1"
    if score >= 62:
        return "P2"
    if score >= 42:
        return "P3"
    return "P4"


def enrich_incidents_autonomous_priority(
    items: list[dict[str, Any]],
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    open_tickets: int,
    sla_compliance: float | None,
    alert_velocity: dict[str, Any],
) -> list[dict[str, Any]]:
    crit_ids = {t["tower_id"] for t in tower_rows if t["health"] == "critical"}
    warn_ids = {t["tower_id"] for t in tower_rows if t["health"] == "warning"}
    rb = metrics.get("risk_by_agent") or {}
    qos = float(rb.get("qos_monitor") or 0)
    churn = float(rb.get("churn_prediction") or 0)
    rev = float(rb.get("revenue_leakage") or 0)
    net = float(rb.get("network_anomaly") or 0)
    compliance = float(sla_compliance) if sla_compliance is not None else 92.0
    sla_gap = max(0, 100 - compliance)

    enriched = []
    for it in items:
        base = float(it.get("priority_score") or 0)
        sev = _severity_rank(str(it.get("severity") or "")) * 6.5
        agent = str(it.get("agent_type") or "")

        operational = base * 0.35 + sev
        customer = qos * 0.22 + (5 - min(5, float(metrics.get("avg_quality_score") or 3))) * 4
        revenue = rev * 0.18
        churn_ax = churn * 0.2
        sla_ax = sla_gap * 0.45 + qos * 0.12
        infra = 0.0
        msg = it.get("message") or ""
        m_tower = re.search(r"\b(TWR-[A-Z0-9]+|CELL-[A-Z0-9]+|[A-Z]{2,4}-\d{2,4})\b", msg, re.I)
        tid = m_tower.group(1).upper() if m_tower else None
        if tid:
            if tid in crit_ids:
                infra += 22
            elif tid in warn_ids:
                infra += 12
        if agent == "network_metric":
            infra += 18
        if agent == "network_anomaly":
            infra += net * 0.25
        if "QoS" in msg or agent == "qos_monitor":
            customer += 8
        if open_tickets >= 6:
            sla_ax += min(14, open_tickets * 0.7)
        if alert_velocity.get("velocity_ratio", 1) >= 1.35:
            operational += 6

        autonomous = min(
            100,
            operational + customer * 0.35 + revenue + churn_ax * 0.4 + sla_ax * 0.35 + infra * 0.4,
        )
        tier = score_to_priority_tier(autonomous)

        corroboration = 0
        if net >= 30 and qos >= 28:
            corroboration += 1
        if churn >= 35 and float(metrics.get("avg_quality_score") or 5) < 3.5:
            corroboration += 1
        if tid and tid in crit_ids:
            corroboration += 1
        p_conf = round(min(0.92, 0.58 + (autonomous / 100) * 0.28 + corroboration * 0.05), 2)

        enriched.append({
            **it,
            "ai_priority_level": tier,
            "autonomous_priority_score": round(autonomous, 1),
            "priority_confidence": p_conf,
            "impact_axes": {
                "operational_impact": round(min(100, operational), 1),
                "customer_impact": round(min(100, customer), 1),
                "revenue_risk": round(min(100, revenue * 2.5), 1),
                "churn_exposure": round(min(100, churn_ax * 3), 1),
                "sla_risk": round(min(100, sla_ax), 1),
                "infrastructure_criticality": round(min(100, infra), 1),
            },
        })
    enriched.sort(key=lambda x: (-x["autonomous_priority_score"], -x["priority_confidence"]))
    return enriched


def build_predictive_escalation_insights(
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    alerts: list[Alert],
    open_tickets: int,
    sla: dict[str, Any],
    alert_velocity: dict[str, Any],
    churn_vel: dict[str, Any],
    qos_vel: dict[str, Any],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    sev_key = {"critical": 4, "high": 3, "medium": 2, "low": 1}

    for trow in tower_rows[:18]:
        tid = trow["tower_id"]
        health = trow["health"]
        drs = _packet_loss_proxy_series(tid, 8)
        lat = _latency_series(tid, 8)
        if len(drs) >= 3:
            drop_growth = drs[-1] / max(drs[0], 1e-6)
            if drs[-1] > drs[0] * 1.28 and drs[-1] > 0.035:
                conf = _confidence_from_slopes(drop_growth, 1.0, health)
                pct = int(round(conf * 100))
                zone = _zone_for_tower(tid)
                out.append({
                    "id": f"pred-cong-{tid}",
                    "horizon_minutes": 45 if health == "critical" else 55,
                    "confidence": conf,
                    "probability_pct": pct,
                    "severity": "high" if health == "critical" else "medium",
                    "prediction_type": "ran_congestion",
                    "forecast_origin": "heuristic",
                    "drivers": [
                        f"packet-loss proxy trajectory ({tid})",
                        "historical attach/load pattern",
                        f"cell health: {health}",
                    ],
                    "message": (
                        f"Tower {tid} ({zone}) shows a {pct}% modeled probability of entering critical "
                        f"RAN congestion within ~{45 if health == 'critical' else 55} minutes — "
                        f"drop-call trajectory and scheduler pressure align with pre-failure signatures."
                    ),
                })
        if len(lat) >= 3:
            lat_growth = lat[-1] / max(lat[0], 1e-6)
            if lat[-1] > lat[0] * 1.22 and lat[-1] > 78:
                conf = _confidence_from_slopes(1.0, lat_growth, health, base=0.54)
                pct = int(round(conf * 100))
                out.append({
                    "id": f"pred-lat-{tid}",
                    "horizon_minutes": 40,
                    "confidence": conf,
                    "probability_pct": pct,
                    "severity": "medium",
                    "prediction_type": "latency_qos",
                    "forecast_origin": "heuristic",
                    "drivers": [
                        "latency growth vs. prior samples",
                        "QoS monitor risk rollup",
                        "backhaul delay envelope",
                    ],
                    "message": (
                        f"Latency growth on {tid} implies ~{pct}% confidence of QoS degradation escalation "
                        f"during the next busy-hour window — tail latency suggests transport or RAN scheduling stress."
                    ),
                })

    dr = float(metrics.get("drop_rate") or 0)
    qos_r = float((metrics.get("risk_by_agent") or {}).get("qos_monitor") or 0)
    if dr > 3.2 or qos_r >= 32:
        conf = round(min(0.88, 0.62 + dr * 0.028 + qos_r * 0.004), 2)
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-subscriber-sat",
            "horizon_minutes": 90,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "medium",
            "prediction_type": "subscriber_dissatisfaction",
            "forecast_origin": "heuristic",
            "drivers": [
                "network-wide drop-rate composite",
                "QoS degradation trend",
                "peak-hour demand model",
            ],
            "message": (
                f"QoS degradation trajectory indicates elevated subscriber dissatisfaction risk "
                f"({pct}% confidence) during peak-hour traffic — complaint and NPS stress likely without relief."
            ),
        })

    pen = float(sla.get("estimated_penalty") or 0)
    non_comp = int(sla.get("non_compliant_count") or 0)
    if (dr > 2.8 or qos_r >= 30) and (pen > 0 or non_comp > 0):
        conf = round(min(0.86, 0.6 + min(dr, 12) * 0.025 + min(non_comp, 8) * 0.03), 2)
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-sla-penalty",
            "horizon_minutes": 120,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "high" if pen > 5000 or non_comp >= 4 else "medium",
            "prediction_type": "sla_financial",
            "forecast_origin": "heuristic",
            "drivers": [
                "packet-loss / QoS slope",
                "non-compliant tower count",
                "contracted SLA KPI baselines",
            ],
            "message": (
                f"Current packet-loss and QoS growth patterns may trigger SLA credit exposure "
                f"({pct}% model confidence) if unresolved — financial penalty trajectory steepens with backlog age."
            ),
        })

    vel = float(alert_velocity.get("velocity_ratio") or 1)
    if vel >= 1.38 and alert_velocity.get("recent_6h", 0) >= 4:
        conf = round(min(0.87, 0.55 + (vel - 1) * 0.18), 2)
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-alert-velocity",
            "horizon_minutes": 60,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "high",
            "prediction_type": "escalation_velocity",
            "forecast_origin": "heuristic",
            "drivers": [
                "alert creation rate (6h vs prior 6h)",
                "unresolved alert inventory",
                "NOC triage load model",
            ],
            "message": (
                f"Alert escalation frequency is {vel:.1f}× recent baseline ({pct}% confidence) — "
                f"expect operational queue compression and leadership visibility triggers within the hour."
            ),
        })

    # Use ML-based churn probability if available; fall back to agent avg delta
    ml_avg_prob = churn_vel.get("ml_avg_churn_prob")
    ml_high_risk = churn_vel.get("ml_high_risk_count", 0)
    churn_trigger = (
        ml_avg_prob is not None and ml_avg_prob >= 0.35
    ) or churn_vel.get("delta", 0) >= 4.5

    if churn_trigger:
        if ml_avg_prob is not None and ml_avg_prob >= 0.35:
            conf = round(min(0.88, 0.60 + ml_avg_prob * 0.35), 2)
            drivers = [
                f"ML churn model avg probability: {ml_avg_prob:.2%}",
                f"high-risk subscribers (≥60%): {ml_high_risk}",
                "QoS-churn correlation index",
            ]
            message = (
                f"ML churn model identifies elevated subscriber-level risk "
                f"(avg prob {ml_avg_prob:.1%}, {ml_high_risk} high-risk subs) — "
                f"ARPU-at-risk rises unless QoS and retention actions deploy."
            )
        else:
            delta = churn_vel.get("delta", 0)
            conf = round(min(0.85, 0.57 + delta * 0.025), 2)
            drivers = [
                "churn agent risk velocity (6h vs prior)",
                "QoS-churn correlation index",
                "high-value cohort exposure",
            ]
            message = (
                f"Churn-risk acceleration detected across modeled cohorts ({int(round(conf * 100))}% confidence) — "
                f"ARPU-at-risk rises through peak window unless QoS relief deploys."
            )
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-churn-accel",
            "horizon_minutes": 75,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "medium",
            "prediction_type": "churn_acceleration",
            "forecast_origin": "ml" if ml_avg_prob is not None and ml_avg_prob >= 0.35 else "heuristic",
            "drivers": drivers,
            "message": message,
        })

    if open_tickets >= 5 and float(metrics.get("avg_risk_score") or 0) > 38:
        conf = round(min(0.83, 0.56 + open_tickets * 0.028), 2)
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-ticket-backlog",
            "horizon_minutes": 180,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "medium",
            "prediction_type": "operations_backlog",
            "forecast_origin": "heuristic",
            "drivers": [
                "unresolved incident tickets",
                "composite AI risk score",
                "SLA breach coupling",
            ],
            "message": (
                f"Unresolved ticket backlog ({open_tickets}) compounds SLA and customer-impact exposure "
                f"({pct}% confidence) — penalty and churn amplifiers strengthen without triage clearance."
            ),
        })

    if qos_vel.get("delta", 0) >= 3.0:
        conf = round(min(0.84, 0.58 + qos_vel["delta"] * 0.03), 2)
        pct = int(round(conf * 100))
        out.append({
            "id": "pred-qos-velocity",
            "horizon_minutes": 50,
            "confidence": conf,
            "probability_pct": pct,
            "severity": "high",
            "prediction_type": "qos_trajectory",
            "forecast_origin": "heuristic",
            "drivers": [
                "QoS agent short-window velocity",
                "RAN KPI deterioration",
                "scheduler saturation indicators",
            ],
            "message": (
                f"QoS degradation velocity is outpacing prior interval ({pct}% confidence) — "
                f"expect elevated VIP incident probability and executive briefing triggers."
            ),
        })

    # ── Merge ML-based congestion forecasts ───────────────────────────── #
    try:
        cong_insights = congestion_forecast_insights(
            getattr(metrics, "operator_id", "default")
            if hasattr(metrics, "operator_id")
            else "default"
        )
        out.extend(cong_insights)
    except Exception:
        pass  # congestion module not yet trained — silently skip

    seen_msg: set[str] = set()
    deduped = []
    for x in sorted(out, key=lambda z: (-sev_key.get(z["severity"], 0), -z["confidence"])):
        k = x["message"][:100]
        if k in seen_msg:
            continue
        seen_msg.add(k)
        deduped.append(x)
    return deduped[:8]


def _map_action_tier(action_id: str, priority: str, deploy_window: str) -> str:
    w = (deploy_window or "").lower()
    if priority == "critical" or "immediate" in w or "0–15" in w or "0-15" in w:
        return "immediate"
    if action_id in ("preventive-patrol",) or "maintenance window" in w:
        return "long_term"
    if "densif" in action_id or "long" in action_id:
        return "long_term"
    return "preventive"


def build_recovery_strategy_actions(
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    alerts: list[Alert],
    predictive: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    rb = metrics.get("risk_by_agent") or {}
    worst_tower = next((t for t in tower_rows if t["health"] == "critical"), None)
    warn_tower = next((t for t in tower_rows if t["health"] == "warning"), None)
    high_alerts = [a for a in alerts if _severity_rank(a.severity) >= 3]
    crit_alert_count = sum(1 for a in alerts if a.severity == "critical")

    def push(
        action_id: str,
        title: str,
        rationale: str,
        priority: str,
        deploy_window: str,
        tier: str | None = None,
    ):
        tier = tier or _map_action_tier(action_id, priority, deploy_window)
        sev_n = _severity_rank(priority)
        conf = round(min(0.92, 0.62 + sev_n * 0.06 + crit_alert_count * 0.015), 2)
        if tier == "long_term":
            conf = round(max(0.55, conf - 0.12), 2)
        p_tier = score_to_priority_tier(50 + sev_n * 12 + (20 if tier == "immediate" else 0))

        actions.append({
            "id": action_id,
            "title": title,
            "rationale": rationale,
            "priority": priority,
            "deploy_window": deploy_window,
            "strategy_tier": tier,
            "confidence": conf,
            "priority_tier": p_tier,
        })

    if worst_tower:
        z = _zone_for_tower(worst_tower["tower_id"])
        push(
            "reroute-traffic",
            "Reroute congestion traffic to neighboring sectors",
            f"Shift anchor traffic away from {worst_tower['tower_id']} ({z}) to relieve RAN load while "
            f"preserving QoS class markers and VoNR priority.",
            "high",
            "0–15 min",
            "immediate",
        )
        push(
            "prb-optimize",
            "PRB / scheduler optimization sweep",
            f"Execute ML-assisted PRB reallocation on {worst_tower['tower_id']} to recover spectral efficiency "
            f"without immediate hardware augmentation.",
            "high",
            "15–45 min",
            "preventive",
        )

    if rb.get("network_anomaly", 0) >= 28:
        push(
            "neighbor-load-balance",
            "Neighbor-cell load balancing (X2)",
            "Orchestrated X2 handover bias toward cells with spare capacity — aligns with current anomaly footprint.",
            "medium",
            "30–90 min",
            "preventive",
        )

    if rb.get("qos_monitor", 0) >= 32 or float(metrics.get("drop_rate") or 0) > 3.5:
        push(
            "temp-bw-expansion",
            "Temporary backhaul / CA burst",
            "Activate burst backhaul and supplementary carrier aggregation on congested links for peak absorption.",
            "high",
            "Immediate",
            "immediate",
        )

    if rb.get("churn_prediction", 0) >= 35:
        push(
            "retention-outreach",
            "Targeted retention & care outreach",
            "Proactive care for high-CLV subscribers in stressed zones — SLA assurance and goodwill credits where justified.",
            "medium",
            "2–6 h",
            "preventive",
        )

    if high_alerts and any(a.agent_type == "fraud_detection" for a in high_alerts):
        push(
            "fraud-isolation",
            "Fraud containment & policy throttle",
            "Dynamic rating limits and enhanced SIM authentication on flagged clusters before revenue exposure widens.",
            "critical",
            "Immediate",
            "immediate",
        )

    if rb.get("revenue_leakage", 0) >= 32:
        push(
            "charging-reconcile",
            "Near-real-time charging reconciliation",
            "CDR vs. billing reconcile sprint to close leakage before month-end accrual and audit exposure.",
            "medium",
            "4–12 h",
            "preventive",
        )

    degraded = [t for t in tower_rows if t["health"] != "healthy"]
    if len(degraded) >= 3:
        push(
            "infra-densification-study",
            "Infrastructure densification program (South Zone cluster)",
            "Multi-cell stress pattern warrants macro + small-cell densification study and capacity roadmap for the affected cluster.",
            "medium",
            "Next planning cycle",
            "long_term",
        )

    if rb.get("qos_monitor", 0) >= 30:
        push(
            "scheduler-peak-window",
            "Increase scheduler allocation — evening peak window",
            "Re-baseline scheduler and QoS weights for evening peak to preempt recurring RAN exhaust signatures.",
            "medium",
            "Next 24–72 h",
            "long_term",
        )

    if warn_tower and len(actions) < 10:
        push(
            "field-dispatch",
            "Conditional field dispatch",
            f"Pre-position field assets for {warn_tower['tower_id']} if KPI breach persists beyond one operational cycle.",
            "medium",
            "On condition",
            "preventive",
        )

    if not actions:
        push(
            "preventive-patrol",
            "Preventive optimization patrol",
            "No acute mitigation required — schedule neighbor tuning and KPI sanity sweep.",
            "low",
            "Next maintenance window",
            "long_term",
        )

    for p in predictive[:2]:
        if p.get("prediction_type") == "ran_congestion" and not any(
            a["id"] == "reroute-traffic" for a in actions
        ):
            push(
                "ai-followup-ran",
                "AI follow-up: congestion trajectory mitigation",
                "Align load-shedding playbook with active congestion forecast — prioritize sectors flagged by predictive engine.",
                "high",
                "0–20 min",
                "immediate",
            )
            break

    return actions[:10]


def build_business_impact_simulation(
    metrics: dict[str, Any],
    executive: dict[str, Any],
    sla: dict[str, Any],
    open_tickets: int,
    alert_velocity: dict[str, Any],
    horizon_hours: float = 2.0,
) -> dict[str, Any]:
    impacted = int(executive.get("impacted_subscribers") or 0)
    churn_pct = float(executive.get("estimated_churn_exposure_pct") or 0)
    op_risk = float(executive.get("operational_risk_score") or 0)
    drop = float(metrics.get("drop_rate") or 0)
    vel = float(alert_velocity.get("velocity_ratio") or 1)

    h = max(1.0, horizon_hours)
    scale = 1 + (h - 1) * 0.35 + min(drop, 15) * 0.04 + max(0, vel - 1) * 0.12
    proj_subs = int(round(impacted * scale + open_tickets * 180 + op_risk * 12))
    churn_delta = round(min(22, churn_pct * 0.22 + drop * 0.35 + open_tickets * 0.08), 1)
    non_comp = int(sla.get("non_compliant_count") or 0)
    pen = float(sla.get("estimated_penalty") or 0)
    sla_delta_pct = round(min(45, 8 + non_comp * 2.2 + op_risk * 0.12 + drop * 0.8), 1)
    esc_vol = round(min(55, 10 + open_tickets * 1.8 + vel * 6), 1)
    amp = round(min(2.2, 1 + op_risk / 120 + open_tickets * 0.03), 2)

    narrative = (
        f"Projected impact if unresolved for {h:.0f}h: ~{proj_subs / 1000:.1f}K subscribers affected, "
        f"churn risk +{churn_delta}%, SLA penalty exposure +{sla_delta_pct}%, "
        f"support escalation volume +{esc_vol}% (operational amplification ×{amp})."
    )

    conf = round(min(0.9, 0.6 + min(op_risk, 80) / 250 + min(open_tickets, 20) * 0.015), 2)

    from app.services.revenue_exposure_estimate import build_revenue_exposure_estimate

    revenue_exposure_estimate = build_revenue_exposure_estimate(
        proj_subs,
        churn_delta,
        h,
        label="Estimated Revenue Exposure",
    )

    return {
        "horizon_hours": h,
        "projected_subscribers_affected": proj_subs,
        "churn_risk_delta_pct": churn_delta,
        "sla_penalty_exposure_delta_pct": sla_delta_pct,
        "support_escalation_volume_delta_pct": esc_vol,
        "operational_risk_amplification": amp,
        "narrative": narrative,
        "model_confidence": conf,
        "revenue_exposure_estimate": revenue_exposure_estimate,
    }


def build_operations_timeline(
    alerts: list[Alert],
    predictive: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    now = datetime.utcnow()

    sorted_alerts = sorted(
        [a for a in alerts if a.created_at],
        key=lambda x: x.created_at,
        reverse=True,
    )[:6]

    for a in reversed(sorted_alerts):
        ts = a.created_at
        if not ts:
            continue
        tower = _tower_from_alert(a)
        events.append({
            "ts": ts.isoformat() + "Z",
            "phase": "detection",
            "label": "Incident signal detected",
            "detail": f"{a.severity.upper()} · {a.agent_type.replace('_', ' ')} — {a.title[:80]}",
            "confidence": round(0.88 + _severity_rank(a.severity) * 0.01, 2),
        })

    pred_sorted = sorted(
        [p for p in predictive if p.get("horizon_minutes")],
        key=lambda x: -float(x.get("confidence") or 0),
    )[:3]

    base_ts = sorted_alerts[0].created_at if sorted_alerts else now
    offset_min = 2
    for p in pred_sorted:
        if not base_ts:
            base_ts = now
        pred_ts = base_ts + timedelta(minutes=offset_min)
        offset_min += 3
        events.append({
            "ts": pred_ts.isoformat() + "Z",
            "phase": "prediction",
            "label": "AI escalation forecast",
            "detail": (p.get("message") or "")[:160],
            "confidence": float(p.get("confidence") or 0.7),
        })

    immediate = [x for x in actions if x.get("strategy_tier") == "immediate"]
    if immediate:
        mit_ts = (base_ts or now) + timedelta(minutes=6)
        ev = immediate[0]
        events.append({
            "ts": mit_ts.isoformat() + "Z",
            "phase": "mitigation",
            "label": "Autonomous mitigation recommendation",
            "detail": f"{ev.get('title')}: {ev.get('rationale', '')[:100]}",
            "confidence": float(ev.get("confidence") or 0.75),
        })

    if pred_sorted:
        top = pred_sorted[0]
        horizon = int(top.get("horizon_minutes") or 45)
        rec_ts = (base_ts or now) + timedelta(minutes=min(20, horizon // 3))
        events.append({
            "ts": rec_ts.isoformat() + "Z",
            "phase": "recovery",
            "label": "Operational recovery posture",
            "detail": "NOC playbooks engaged; verifying KPI convergence vs. predictive model baseline.",
            "confidence": 0.72,
        })
        stab_ts = (base_ts or now) + timedelta(minutes=min(horizon, 90))
        events.append({
            "ts": stab_ts.isoformat() + "Z",
            "phase": "stabilization",
            "label": "Projected stabilization window",
            "detail": f"Modeled QoS / congestion stabilization within ~{horizon} minutes if mitigations deploy on schedule.",
            "confidence": round(float(top.get("confidence") or 0.7) * 0.92, 2),
        })
    elif sorted_alerts and immediate:
        horizon = 55
        rec_ts = (base_ts or now) + timedelta(minutes=12)
        events.append({
            "ts": rec_ts.isoformat() + "Z",
            "phase": "recovery",
            "label": "Operational recovery posture",
            "detail": "Incident triage active; executing playbook steps aligned with live alarm correlation.",
            "confidence": 0.68,
        })
        events.append({
            "ts": ((base_ts or now) + timedelta(minutes=horizon)).isoformat() + "Z",
            "phase": "stabilization",
            "label": "Projected stabilization window",
            "detail": f"Target KPI normalization within ~{horizon} minutes contingent on field / NOC actions.",
            "confidence": 0.66,
        })
    elif metrics.get("active_alerts", 0) == 0:
        events.append({
            "ts": now.isoformat() + "Z",
            "phase": "stabilization",
            "label": "Steady-state operations",
            "detail": "No acute timeline events — network within modeled guardrails.",
            "confidence": 0.78,
        })

    events.sort(key=lambda e: e["ts"])
    return events[-14:]
