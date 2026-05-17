"""
Executive AI Copilot — synthesizes natural-language answers from live Command Center
snapshot data (predictive, orchestration, business simulation, telemetry). No RNG.
"""
from __future__ import annotations

import re
from typing import Any

INTENT_BRIEFING = "executive_briefing"
INTENT_RISK = "operational_risk"
INTENT_CLUSTER = "unstable_cluster"
INTENT_QOS = "qos_cause"
INTENT_SUBSCRIBERS = "subscriber_risk"
INTENT_BUSINESS_IMPACT = "business_impact"
INTENT_EXEC_INCIDENTS = "exec_incidents"
INTENT_RECOVERY = "recovery_stabilization"
INTENT_GENERAL = "general_overview"


def _orch(snapshot: dict[str, Any]) -> dict[str, Any]:
    return snapshot.get("multi_agent_orchestration") or {}


def _consensus(snapshot: dict[str, Any]) -> dict[str, Any]:
    return _orch(snapshot).get("consensus") or {}


def _exec_summary_block(snapshot: dict[str, Any]) -> dict[str, Any]:
    o = _orch(snapshot)
    return o.get("executive_ai_summary") or {}


def _ai_confidence(snapshot: dict[str, Any]) -> float:
    c = _consensus(snapshot)
    u = float(c.get("unified_decision_confidence") or 0.72)
    a = float(c.get("agreement_strength") or 0.7)
    bis = snapshot.get("business_impact_simulation") or {}
    m = float(bis.get("model_confidence") or 0.68)
    return round(min(0.94, (u + a + m) / 3), 2)


def _worst_cluster(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    zones = snapshot.get("executive_risk", {}).get("service_degradation_zones") or []
    if not zones:
        return None
    rank = {"critical": 3, "warning": 2, "healthy": 1}
    z = sorted(zones, key=lambda x: -rank.get((x.get("health") or "").lower(), 0))
    return z[0]


def _classify_intent(message: str) -> str:
    q = (message or "").lower().strip()
    if not q:
        return INTENT_GENERAL
    if any(
        x in q
        for x in (
            "executive briefing",
            "generate briefing",
            "boardroom",
            "briefing mode",
            "full briefing",
        )
    ):
        return INTENT_BRIEFING
    if "recovery" in q and ("stabil" in q or "probability" in q or "highest" in q):
        return INTENT_RECOVERY
    if "subscriber" in q and ("risk" in q or "at risk" in q):
        return INTENT_SUBSCRIBERS
    if (
        "executive attention" in q
        or ("immediate" in q and "incident" in q)
        or ("executive" in q and "incident" in q and ("attention" in q or "priorit" in q))
    ):
        return INTENT_EXEC_INCIDENTS
    qos_terms = "qos" in q or "quality of service" in q or "packet loss" in q or "latency" in q or "call quality" in q
    if qos_terms and ("cause" in q or "why" in q or "what is causing" in q or "what's causing" in q):
        return INTENT_QOS
    if "degradation" in q and ("qos" in q or "service quality" in q or "experience" in q):
        return INTENT_QOS
    if "cluster" in q or "zone" in q or "unstable" in q or "most unstable" in q:
        return INTENT_CLUSTER
    if "business impact" in q or ("projected" in q and "impact" in q):
        return INTENT_BUSINESS_IMPACT
    if "operational risk" in q or ("risk" in q and ("increas" in q or "why" in q or "elevated" in q)):
        return INTENT_RISK
    if "why" in q and "risk" in q:
        return INTENT_RISK
    return INTENT_GENERAL


def _root_cause_from_snapshot(snapshot: dict[str, Any]) -> str:
    metrics = snapshot.get("metrics_summary") or {}
    rb = metrics.get("risk_by_agent") or {}
    parts = []
    if float(rb.get("qos_monitor") or 0) >= 28:
        parts.append(
            f"QoS monitor risk index {float(rb.get('qos_monitor')):.1f} with drop-rate "
            f"{float(metrics.get('drop_rate') or 0):.1f}% and mean call quality "
            f"{float(metrics.get('avg_quality_score') or 0):.2f}."
        )
    if float(rb.get("network_anomaly") or 0) >= 28:
        parts.append(f"RAN / network anomaly model at {float(rb.get('network_anomaly')):.1f}.")
    if float(rb.get("churn_prediction") or 0) >= 30:
        parts.append(f"Churn prediction pressure at {float(rb.get('churn_prediction')):.1f}.")
    inc = snapshot.get("incident_intelligence") or []
    if inc:
        parts.append(f"Top correlated incident stream: {inc[0].get('message', '')[:160].strip()}")
    z = _worst_cluster(snapshot)
    if z:
        parts.append(
            f"Structural stress concentrated at {z.get('tower_id')} ({z.get('zone')}) — health {z.get('health')}."
        )
    if not parts:
        return (
            "Current telemetry does not show a single dominant failure mode; posture is within blended thresholds."
        )
    return " ".join(parts)


def _business_impact_paragraph(snapshot: dict[str, Any]) -> str:
    bis = snapshot.get("business_impact_simulation") or {}
    ex = snapshot.get("executive_risk") or {}
    if bis.get("narrative"):
        return str(bis["narrative"])
    return (
        f"Operational risk score {ex.get('operational_risk_score', 0)}; churn exposure model "
        f"{ex.get('estimated_churn_exposure_pct', 0)}%; SLA penalty exposure {ex.get('sla_penalty_exposure', 0)}."
    )


def _exec_actions_list(snapshot: dict[str, Any], limit: int = 5) -> list[str]:
    out = []
    summ = _exec_summary_block(snapshot)
    for a in summ.get("executive_attention_areas") or []:
        out.append(str(a))
    for act in (snapshot.get("recommended_actions") or [])[:4]:
        title = act.get("title")
        if title:
            tier = act.get("strategy_tier") or act.get("priority_tier") or ""
            out.append(f"{title}" + (f" ({tier})" if tier else ""))
    seen = set()
    uniq = []
    for x in out:
        if x in seen:
            continue
        seen.add(x)
        uniq.append(x)
    return uniq[:limit]


def _stabilization_text(snapshot: dict[str, Any]) -> str:
    summ = _exec_summary_block(snapshot)
    if summ.get("stabilization_outlook"):
        return str(summ["stabilization_outlook"])
    pred = snapshot.get("predictive_insights") or []
    if pred:
        p = pred[0]
        return (
            f"Forward model: {p.get('message', '')[:200]} Horizon ~{p.get('horizon_minutes')} minutes."
        )
    return "Stabilization outlook tied to execution of prioritized recovery workstreams and SLA containment."


def _follow_ups(snapshot: dict[str, Any], intent: str) -> list[str]:
    rb = (snapshot.get("metrics_summary") or {}).get("risk_by_agent") or {}
    z = _worst_cluster(snapshot)
    sug = []
    if float(rb.get("churn_prediction") or 0) >= 28:
        sug.append("Would you like to review churn exposure trends in degraded zones?")
    if float(rb.get("qos_monitor") or 0) >= 26:
        sug.append("Shall I detail QoS drivers and transport hypotheses for the worst cells?")
    if z and "South" in str(z.get("zone", "")):
        sug.append("Recommend mitigation plan for South Zone cluster?")
    elif z:
        sug.append(f"Generate recovery prioritization briefing for {z.get('zone')}?")
    if not sug:
        sug.append("Generate a full executive briefing for leadership review?")
        sug.append("Which incidents currently drive the highest autonomous priority score?")
    if intent != INTENT_BRIEFING:
        sug.append("Run executive briefing mode with boardroom-ready formatting?")
    return sug[:4]


def build_executive_briefing(snapshot: dict[str, Any]) -> dict[str, Any]:
    summ = _exec_summary_block(snapshot)
    ex = snapshot.get("executive_risk") or {}
    inc = snapshot.get("incident_intelligence") or []
    pred = snapshot.get("predictive_insights") or []
    orch = _orch(snapshot)
    unified = orch.get("unified_decision") or {}
    bis = snapshot.get("business_impact_simulation") or {}

    priority_lines = []
    for it in inc[:5]:
        tier = it.get("ai_priority_level") or ""
        msg = (it.get("message") or "")[:120]
        if msg:
            priority_lines.append(f"{tier} {msg}".strip())

    pred_line = (pred[0].get("message") if pred else "") or "No acute horizon forecast."

    exec_summary = summ.get("headline") or unified.get("statement") or (
        "Executive briefing: operational posture synthesized from live assurance, experience, and SLA streams."
    )

    root = _root_cause_from_snapshot(snapshot)
    biz = _business_impact_paragraph(snapshot)
    conf = _ai_confidence(snapshot)
    actions = _exec_actions_list(snapshot, 6)
    stab = _stabilization_text(snapshot)

    posture = summ.get("operational_posture") or (
        f"Risk score {ex.get('operational_risk_score')}; open tickets {ex.get('open_incident_tickets')}; "
        f"severity {ex.get('business_impact_severity')}."
    )
    outlook = summ.get("business_risk_outlook") or biz

    briefing_body = "\n\n".join(
        [
            f"Operational posture\n{posture}",
            f"Business risk overview\n{outlook}",
            f"Priority escalations\n" + ("\n".join(f"• {p}" for p in priority_lines) or "• None above P3 threshold."),
            f"Stabilization forecast\n{stab}",
            f"Horizon intelligence\n{pred_line}",
            f"Recommended leadership actions\n" + "\n".join(f"• {a}" for a in actions),
            f"Business impact (modeled)\n{bis.get('narrative', biz)}",
        ]
    )

    return {
        "executive_summary": exec_summary,
        "root_cause_analysis": root,
        "business_impact": biz,
        "ai_confidence_level": conf,
        "recommended_executive_actions": actions,
        "stabilization_outlook": stab,
        "follow_up_suggestions": _follow_ups(snapshot, INTENT_BRIEFING),
        "query_intent": INTENT_BRIEFING,
        "briefing_document": briefing_body,
        "boardroom_header": "TelCortex AI — Executive operational briefing",
    }


def synthesize_copilot_response(snapshot: dict[str, Any], message: str, briefing: bool = False) -> dict[str, Any]:
    if briefing or _classify_intent(message) == INTENT_BRIEFING:
        return build_executive_briefing(snapshot)

    intent = _classify_intent(message)
    ex = snapshot.get("executive_risk") or {}
    metrics = snapshot.get("metrics_summary") or {}
    rb = metrics.get("risk_by_agent") or {}
    inc = snapshot.get("incident_intelligence") or []
    orch = _orch(snapshot)
    unified = orch.get("unified_decision") or {}
    consensus = _consensus(snapshot)
    bis = snapshot.get("business_impact_simulation") or {}
    pred = snapshot.get("predictive_insights") or []
    actions = snapshot.get("recommended_actions") or []

    conf = _ai_confidence(snapshot)
    root = _root_cause_from_snapshot(snapshot)
    biz = _business_impact_paragraph(snapshot)
    actions_list = _exec_actions_list(snapshot, 5)
    stab = _stabilization_text(snapshot)

    if intent == INTENT_RISK:
        trend = ex.get("trend", "stable")
        exec_summary = (
            f"Operational risk is indexed at {ex.get('operational_risk_score')} with a {trend} trajectory. "
            f"Active alerts {metrics.get('active_alerts', 0)}; critical {metrics.get('critical_alerts', 0)}."
        )
        root = (
            f"Drivers: composite AI risk {metrics.get('avg_risk_score')}, incident backlog "
            f"{ex.get('open_incident_tickets')}, and churn exposure model {ex.get('estimated_churn_exposure_pct')}%. "
            + root
        )
    elif intent == INTENT_CLUSTER:
        z = _worst_cluster(snapshot)
        if z:
            exec_summary = (
                f"The most stressed footprint is {z.get('zone')} (cell {z.get('tower_id')}, {z.get('health')})."
            )
        else:
            exec_summary = "No degraded clusters in the current rollup — cell health is nominal across sampled sites."
        root = root if z else "No localized RAN fault signature dominates; maintain preventive patrol."
    elif intent == INTENT_QOS:
        exec_summary = (
            f"QoS intelligence reads {float(rb.get('qos_monitor') or 0):.1f} with network-wide drop-rate "
            f"{float(metrics.get('drop_rate') or 0):.1f}% and mean quality {float(metrics.get('avg_quality_score') or 0):.2f}."
        )
        root = (
            f"Primary contributors: elevated QoS model score, packet-loss proxy from CDR/drop statistics, "
            f"and any correlated RAN instability ({float(rb.get('network_anomaly') or 0):.1f} anomaly index). "
        ) + root
    elif intent == INTENT_SUBSCRIBERS:
        imp = ex.get("impacted_subscribers", 0)
        proj = bis.get("projected_subscribers_affected", imp)
        exec_summary = (
            f"High-risk subscriber exposure (24h model) is approximately {imp:,}; "
            f"simulated widen-to-impact approaches {proj:,} if stress persists."
        )
        root = (
            f"Cohort pressure ties to QoS ({float(rb.get('qos_monitor') or 0):.1f}) and churn model "
            f"({float(rb.get('churn_prediction') or 0):.1f}). "
        ) + root
    elif intent == INTENT_BUSINESS_IMPACT:
        exec_summary = bis.get("narrative") or _business_impact_paragraph(snapshot)
        root = root
    elif intent == INTENT_EXEC_INCIDENTS:
        p1 = [i for i in inc if (i.get("ai_priority_level") or "") == "P1"]
        top = p1 or inc[:4]
        lines = [f"{i.get('ai_priority_level', '')}: {(i.get('message') or '')[:100]}" for i in top]
        exec_summary = "Incidents warranting executive visibility: " + (
            "; ".join(lines) if lines else "None currently above autonomous P2 threshold."
        )
    elif intent == INTENT_RECOVERY:
        immediate = [a for a in actions if a.get("strategy_tier") == "immediate"]
        pool = immediate or actions
        best = max(pool, key=lambda a: float(a.get("confidence") or 0)) if pool else None
        if best:
            exec_summary = (
                f"Highest-confidence stabilization path: «{best.get('title')}» "
                f"({float(best.get('confidence') or 0) * 100:.0f}% strategy confidence, {best.get('deploy_window')} window)."
            )
            root = (best.get("rationale") or "") + " " + _stabilization_text(snapshot)
        else:
            exec_summary = "No ranked recovery actions in queue — posture is stable or awaiting new telemetry."
    else:
        exec_summary = unified.get("statement") or (
            f"Unified posture: operational risk {ex.get('operational_risk_score')}, "
            f"business severity {ex.get('business_impact_severity')}. "
            f"Agent consensus confidence {float(consensus.get('unified_decision_confidence') or 0) * 100:.0f}%."
        )

    return {
        "executive_summary": exec_summary.strip(),
        "root_cause_analysis": root.strip(),
        "business_impact": biz.strip(),
        "ai_confidence_level": conf,
        "recommended_executive_actions": actions_list,
        "stabilization_outlook": stab.strip(),
        "follow_up_suggestions": _follow_ups(snapshot, intent),
        "query_intent": intent,
        "briefing_document": None,
        "boardroom_header": None,
    }


def validate_copilot_message(message: str) -> tuple[bool, str]:
    if not message or not message.strip():
        return False, "Message required"
    if len(message) > 2000:
        return False, "Message too long (max 2000 characters)"
    return True, ""


def sanitize_message(message: str) -> str:
    return re.sub(r"\s+", " ", (message or "").strip())[:2000]
