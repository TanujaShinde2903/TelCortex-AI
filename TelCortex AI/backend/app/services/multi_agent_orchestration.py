"""
Multi-Agent Autonomous Collaboration — orchestrates specialized telecom AI agents
with signal exchange, consensus, and negotiation-driven prioritization.

All relationships and scores derive from live metrics, alerts, and SLA state (no RNG).
"""
from __future__ import annotations

from typing import Any

from app.models.alert import Alert
from app.services.predictive_incident_engine import score_to_priority_tier

SEVERITY_WEIGHT = {"critical": 1.0, "high": 0.7, "medium": 0.45, "low": 0.2}

# Orchestration agents (conceptual) ↔ platform agent_types / domains
AGENT_REGISTRY: list[dict[str, Any]] = [
    {
        "id": "network_stability",
        "name": "Network Stability Agent",
        "role": "RAN, transport & cell health",
        "alert_types": ("network_anomaly", "network_metric"),
        "risk_key": "network_anomaly",
    },
    {
        "id": "qos_intelligence",
        "name": "QoS Intelligence Agent",
        "role": "Latency, drop rate & experience KPIs",
        "alert_types": ("qos_monitor",),
        "risk_key": "qos_monitor",
    },
    {
        "id": "churn_prevention",
        "name": "Churn Prevention Agent",
        "role": "Retention & subscriber satisfaction risk",
        "alert_types": ("churn_prediction",),
        "risk_key": "churn_prediction",
    },
    {
        "id": "revenue_assurance",
        "name": "Revenue Assurance Agent",
        "role": "Charging, rating & leakage control",
        "alert_types": ("revenue_leakage",),
        "risk_key": "revenue_leakage",
    },
    {
        "id": "fraud_intelligence",
        "name": "Fraud Intelligence Agent",
        "role": "SIM-box, bypass & abuse patterns",
        "alert_types": ("fraud_detection",),
        "risk_key": "fraud_detection",
    },
    {
        "id": "sla_compliance",
        "name": "SLA Compliance Agent",
        "role": "Contracted KPIs & penalty exposure",
        "alert_types": ("timeseries_analyzer",),
        "risk_key": None,
    },
    {
        "id": "recovery_strategy",
        "name": "Recovery Strategy Agent",
        "role": "Mitigation sequencing & runbook synthesis",
        "alert_types": tuple(),
        "risk_key": None,
    },
]


def _severity_rank(sev: str) -> int:
    return {"critical": 4, "high": 3, "medium": 2, "low": 1}.get((sev or "").lower(), 0)


def _alert_weight_sum(open_alerts: list[Alert], agent_id: str) -> float:
    spec = next((a for a in AGENT_REGISTRY if a["id"] == agent_id), None)
    if not spec:
        return 0.0
    types = set(spec.get("alert_types") or ())
    s = 0.0
    for al in open_alerts:
        if al.agent_type in types:
            s += SEVERITY_WEIGHT.get(al.severity, 0.35)
    return s


def _tower_stress_score(tower_rows: list[dict[str, Any]]) -> float:
    crit = sum(1 for t in tower_rows if t["health"] == "critical")
    warn = sum(1 for t in tower_rows if t["health"] == "warning")
    return min(100, crit * 22 + warn * 9)


def compute_agent_states(
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    alerts: list[Alert],
    sla: dict[str, Any],
    churn_v: dict[str, Any],
    qos_v: dict[str, Any],
    vel: dict[str, Any],
    open_tickets: int,
) -> dict[str, dict[str, Any]]:
    rb = metrics.get("risk_by_agent") or {}
    drop = float(metrics.get("drop_rate") or 0)
    avg_q = float(metrics.get("avg_quality_score") or 4)
    compliance = sla.get("overall_compliance")
    try:
        comp_f = float(compliance) if compliance is not None else 94.0
    except (TypeError, ValueError):
        comp_f = 94.0
    non_comp = int(sla.get("non_compliant_count") or 0)
    penalty = float(sla.get("estimated_penalty") or 0)
    tower_stress = _tower_stress_score(tower_rows)
    vel_r = float(vel.get("velocity_ratio") or 1)

    states: dict[str, dict[str, Any]] = {}

    for spec in AGENT_REGISTRY:
        aid = spec["id"]
        rk = spec.get("risk_key")
        risk = float(rb.get(rk) or 0) if rk else 0.0
        aw = _alert_weight_sum(alerts, aid)

        if aid == "network_stability":
            activity = min(100, tower_stress * 0.55 + risk * 0.45 + aw * 12)
            signal = f"Cell stress index {tower_stress:.0f}; anomaly risk {risk:.1f}"
        elif aid == "qos_intelligence":
            qd = float(qos_v.get("delta") or 0)
            activity = min(100, risk * 0.5 + drop * 3.2 + max(0, 5 - avg_q) * 8 + aw * 14 + max(0, qd) * 1.8)
            signal = (
                f"QoS model {risk:.1f}; drop-rate {drop:.1f}% · quality {avg_q:.2f}; "
                f"short-window velocity Δ {qd:+.1f}"
            )
        elif aid == "churn_prevention":
            churn_delta = float(churn_v.get("delta") or 0)
            activity = min(100, risk * 0.55 + max(0, churn_delta) * 2.5 + aw * 13 + (100 - avg_q * 18) * 0.15)
            signal = f"Churn risk {risk:.1f}; velocity Δ {churn_delta:+.1f} vs prior window"
        elif aid == "revenue_assurance":
            activity = min(100, risk * 0.6 + aw * 15)
            signal = f"Leakage risk {risk:.1f}; open assurance-aligned alerts weighted {aw:.1f}"
        elif aid == "fraud_intelligence":
            activity = min(100, risk * 0.65 + aw * 18)
            signal = f"Fraud model {risk:.1f}; weighted alert pressure {aw:.1f}"
        elif aid == "sla_compliance":
            activity = min(100, (100 - comp_f) * 1.2 + non_comp * 7 + min(penalty / 500, 25) + aw * 10)
            signal = f"Compliance {comp_f:.1f}%; {non_comp} non-compliant sites; penalty model {penalty:.0f}"
        else:  # recovery_strategy
            crit_alerts = sum(1 for a in alerts if a.severity == "critical")
            activity = min(
                100,
                open_tickets * 2.8 + crit_alerts * 9 + vel_r * 14 + tower_stress * 0.25,
            )
            signal = (
                f"Backlog {open_tickets} tickets; critical alarms {crit_alerts}; "
                f"escalation velocity ×{vel_r:.2f}"
            )

        escalation = aw >= 1.2 or (rk and risk >= 38) or (aid == "sla_compliance" and non_comp >= 2)
        if aid == "network_stability" and tower_stress >= 25:
            escalation = True
        if aid == "recovery_strategy" and (open_tickets >= 4 or vel_r >= 1.35):
            escalation = True

        contributing = activity >= 18.0
        conf = round(
            min(0.92, 0.54 + activity / 220 + (0.06 if contributing else 0) + min(aw, 4) * 0.02),
            2,
        )

        states[aid] = {
            "id": aid,
            "name": spec["name"],
            "role": spec["role"],
            "activity_score": round(activity, 1),
            "confidence": conf,
            "contributing": contributing,
            "escalation_active": escalation,
            "domain_signal_summary": signal,
        }

    return states


def build_collaboration_edges(
    states: dict[str, dict[str, Any]],
    metrics: dict[str, Any],
    alerts: list[Alert],
    sla: dict[str, Any],
) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    rb = metrics.get("risk_by_agent") or {}
    qos = float(rb.get("qos_monitor") or 0)
    churn = float(rb.get("churn_prediction") or 0)
    rev = float(rb.get("revenue_leakage") or 0)
    fraud = float(rb.get("fraud_detection") or 0)
    net = float(rb.get("network_anomaly") or 0)
    non_comp = int(sla.get("non_compliant_count") or 0)
    comp = sla.get("overall_compliance")
    try:
        comp_f = float(comp) if comp is not None else 94.0
    except (TypeError, ValueError):
        comp_f = 94.0

    def add(src: str, tgt: str, relationship: str, strength: float, rationale: str):
        if strength < 0.12:
            return
        edges.append({
            "source": src,
            "target": tgt,
            "relationship": relationship,
            "collaboration_confidence": round(min(0.94, 0.5 + strength), 2),
            "rationale": rationale,
        })

    # QoS → churn review when both elevated
    if qos >= 26 and churn >= 24:
        s = min(1, (qos + churn) / 120)
        add(
            "qos_intelligence",
            "churn_prevention",
            "QoS Agent triggered Churn Agent review",
            s,
            "Degraded experience KPIs correlate with modeled churn acceleration.",
        )

    # Fraud → revenue assurance
    fraud_alerts = sum(1 for a in alerts if a.agent_type == "fraud_detection" and not a.is_resolved)
    if fraud >= 28 or fraud_alerts >= 1:
        if rev >= 22 or fraud_alerts >= 1:
            s = min(1, fraud / 90 + rev / 100 + fraud_alerts * 0.15)
            add(
                "fraud_intelligence",
                "revenue_assurance",
                "Fraud Agent escalated Revenue Assurance validation",
                s,
                "High-velocity usage anomalies require charging-path integrity checks.",
            )

    # Network → QoS handoff
    if net >= 28 and qos >= 22:
        s = min(1, (net + qos) / 100)
        add(
            "network_stability",
            "qos_intelligence",
            "Network Agent invoked QoS co-analysis",
            s,
            "RAN instability signatures overlap QoS degradation envelope.",
        )

    # SLA → recovery
    if non_comp >= 1 or comp_f < 93.5:
        s = min(1, (100 - comp_f) / 35 + non_comp * 0.08)
        add(
            "sla_compliance",
            "recovery_strategy",
            "SLA Agent triggered Recovery Strategy optimization",
            s,
            "Contract KPI drift requires coordinated mitigation sequencing.",
        )

    # QoS → SLA when experience hurts compliance posture
    if qos >= 32 and (comp_f < 94 or non_comp >= 1):
        s = min(1, qos / 85 + (100 - comp_f) / 40)
        add(
            "qos_intelligence",
            "sla_compliance",
            "QoS Agent flagged SLA breach trajectory",
            s,
            "Service quality decay tightens SLA margin against committed targets.",
        )

    # Churn elevates QoS priority (reverse signal for matrix)
    if churn >= 35 and qos >= 20:
        s = min(1, churn / 95 + qos / 110)
        add(
            "churn_prevention",
            "qos_intelligence",
            "Churn Agent elevated QoS incident weighting",
            s,
            "Retention risk demands accelerated QoS triage in affected cohorts.",
        )

    # Network → recovery when structural stress
    ts = states.get("network_stability", {}).get("activity_score") or 0
    if ts >= 40:
        s = min(1, ts / 100)
        add(
            "network_stability",
            "recovery_strategy",
            "Network Agent requested recovery playbook alignment",
            s,
            "Multi-cell stress pattern requires synchronized field/NOC response.",
        )

    return edges


def compute_consensus(states: dict[str, dict[str, Any]]) -> dict[str, Any]:
    agents_list = [states[k] for k in states]
    confs = [a["confidence"] for a in agents_list if a["contributing"]]
    if not confs:
        confs = [a["confidence"] for a in agents_list]
    weights = [max(0.15, a["activity_score"] / 100) for a in agents_list if a["contributing"]] or [
        max(0.2, a["activity_score"] / 100) for a in agents_list
    ]
    w_sum = sum(weights)
    weighted = sum(c * w for c, w in zip([a["confidence"] for a in agents_list], weights)) / w_sum
    unified = round(min(0.94, weighted), 2)

    mean_c = sum(confs) / len(confs)
    var = sum((c - mean_c) ** 2 for c in confs) / max(len(confs), 1)
    stdev = var ** 0.5
    agreement = round(max(0.35, min(1, 1 - stdev * 2.2)), 2)

    divergent: list[dict[str, Any]] = []
    n = states.get("network_stability", {})
    q = states.get("qos_intelligence", {})
    if n.get("activity_score", 0) < 28 and q.get("activity_score", 0) > 52:
        divergent.append({
            "agents": ["network_stability", "qos_intelligence"],
            "note": "Telemetry-stable RAN vs elevated QoS stress — validate transport and core paths.",
            "tension_score": round(min(1, (q["activity_score"] - n["activity_score"]) / 100), 2),
        })
    ch = states.get("churn_prevention", {})
    if ch.get("activity_score", 0) > 50 and q.get("activity_score", 0) < 25:
        divergent.append({
            "agents": ["churn_prevention", "qos_intelligence"],
            "note": "Churn signals without QoS corroboration — check billing and competitor actions.",
            "tension_score": 0.42,
        })

    return {
        "per_agent_confidence": {a["id"]: a["confidence"] for a in agents_list},
        "unified_decision_confidence": unified,
        "agreement_strength": agreement,
        "confidence_spread": round(stdev, 3),
        "divergent_intelligence": divergent,
    }


def build_consensus_details(
    states: dict[str, dict[str, Any]],
    consensus: dict[str, Any],
) -> dict[str, Any]:
    """
    Derive vote-level consensus breakdown from agent escalation flags.
    Each agent votes Escalate when ``escalation_active`` is True, else Monitor.
  """
    agents_list = sorted(states.values(), key=lambda a: -a["activity_score"])
    agent_votes: list[dict[str, Any]] = []
    for agent in agents_list:
        escalating = bool(agent.get("escalation_active"))
        agent_votes.append({
            "agent_id":            agent["id"],
            "agent_name":          agent["name"],
            "vote":                "Escalate" if escalating else "Monitor",
            "escalation_active":   escalating,
            "confidence":          agent.get("confidence"),
            "contributing":        bool(agent.get("contributing")),
            "activity_score":      agent.get("activity_score"),
        })

    escalate_count = sum(1 for v in agent_votes if v["vote"] == "Escalate")
    monitor_count = len(agent_votes) - escalate_count
    if escalate_count > monitor_count:
        decision = "Escalate"
    elif monitor_count > escalate_count:
        decision = "Monitor"
    else:
        decision = "Escalate" if escalate_count >= len(agent_votes) / 2 else "Monitor"

    agents_agreeing = sum(1 for v in agent_votes if v["vote"] == decision)

    return {
        "consensus_pct":            round(float(consensus.get("agreement_strength", 0)) * 100, 1),
        "unified_confidence_pct":   round(float(consensus.get("unified_decision_confidence", 0)) * 100, 1),
        "agents_agreeing":          agents_agreeing,
        "agents_total":             len(agent_votes),
        "decision":                 decision,
        "agent_votes":              agent_votes,
        "confidence_spread":        consensus.get("confidence_spread"),
        "escalate_count":           escalate_count,
        "monitor_count":            monitor_count,
    }


def build_unified_operational_decision(
    states: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    metrics: dict[str, Any],
    executive: dict[str, Any],
    sla: dict[str, Any],
    zones: list[str],
) -> dict[str, Any]:
    rb = metrics.get("risk_by_agent") or {}
    ranked = sorted(states.values(), key=lambda x: -x["activity_score"])
    top = [r["id"] for r in ranked[:3] if r["contributing"]] or [ranked[0]["id"]]
    primary_zone = zones[0] if zones else "the South Zone access ring"
    qos = float(rb.get("qos_monitor") or 0)
    churn = float(rb.get("churn_prediction") or 0)
    net = float(rb.get("network_anomaly") or 0)
    fraud = float(rb.get("fraud_detection") or 0)
    rev = float(rb.get("revenue_leakage") or 0)
    lead_name = ranked[0]["name"] if ranked else "Lead Agent"
    lead_score = ranked[0]["activity_score"] if ranked else 0
    n_edges = len(edges)
    try:
        comp_f = float(sla.get("overall_compliance") or 94)
    except (TypeError, ValueError):
        comp_f = 94.0
    penalty = float(sla.get("estimated_penalty") or 0)
    non_comp = int(sla.get("non_compliant_count") or 0)
    open_tickets = int(executive.get("open_incident_tickets") or 0)
    churn_pct = float(executive.get("estimated_churn_exposure_pct") or 0)

    if qos >= 30 and churn >= 28 and comp_f < 94:
        statement = (
            f"Combined telemetry from QoS ({qos:.0f} risk index), churn acceleration ({churn_pct:.1f}% exposure), "
            f"and SLA instability ({comp_f:.1f}% compliance, {non_comp} non-compliant sites) "
            f"indicates escalating operational risk in {primary_zone}. "
            f"{lead_name} leads with {n_edges} active collaboration pathways — coordinated mitigation required."
        )
    elif qos >= 28 and churn >= 26:
        statement = (
            f"QoS Intelligence ({qos:.0f} risk) and Churn Prevention ({churn:.0f} risk) converge on "
            f"subscriber experience deterioration in {primary_zone}. "
            f"Churn exposure at {churn_pct:.1f}% — prioritize experience restoration and retention assurance immediately."
        )
    elif net >= 32 and qos >= 26:
        statement = (
            f"RAN Anomaly ({net:.0f} risk) and QoS Intelligence ({qos:.0f} risk) streams align on "
            f"transport or scheduling stress in {primary_zone}. "
            f"{n_edges} collaboration pathways active — coordinated RAN–transport mitigation recommended."
        )
    elif executive.get("business_impact_severity") == "severe":
        # Sub-conditions to produce specific wording based on the dominant signal
        if net >= 28:
            statement = (
                f"Network Stability Agent flags critical RAN stress (risk {net:.0f}) in {primary_zone}; "
                f"{lead_name} activity at {lead_score:.0f} — {open_tickets} open tickets, {n_edges} collaboration "
                "pathways active. Initiate coordinated field recovery immediately."
            )
        elif fraud >= 28 or rev >= 28:
            statement = (
                f"Revenue & Fraud intelligence convergence detected in {primary_zone} — "
                f"fraud risk {fraud:.0f}, revenue leakage risk {rev:.0f}. "
                f"{lead_name} leads; SLA compliance at {comp_f:.1f}%. "
                "Activate charging-path integrity checks and containment workstreams."
            )
        elif penalty > 0 or non_comp >= 1:
            statement = (
                f"SLA Compliance Agent reports {non_comp} non-compliant site(s) and ₹{penalty:,.0f} penalty exposure "
                f"in {primary_zone}. {lead_name} activity at {lead_score:.0f} — "
                f"{n_edges} collaboration pathways engaged; synchronize SLA containment and recovery immediately."
            )
        else:
            statement = (
                f"Multi-agent consensus: severe business-impact posture in {primary_zone} — "
                f"{lead_name} leads ({lead_score:.0f} activity score) across {n_edges} collaboration pathway(s); "
                f"{open_tickets} open incident ticket(s), churn exposure {churn_pct:.1f}%. "
                "Synchronize recovery, assurance, and SLA containment workstreams immediately."
            )
    else:
        statement = (
            f"Cross-domain agent synthesis indicates managed operational risk in {primary_zone} — "
            f"{lead_name} leads (activity {lead_score:.0f}); {n_edges} active collaboration pathway(s). "
            f"QoS {qos:.0f} · Churn {churn:.0f} · Network {net:.0f} · SLA compliance {comp_f:.1f}%."
        )

    return {
        "statement": statement,
        "leading_agents": top[:3],
        "synthesis_stage": "converged" if len(edges) >= 2 else "converging",
    }


def build_executive_ai_summary(
    states: dict[str, dict[str, Any]],
    consensus: dict[str, Any],
    metrics: dict[str, Any],
    executive: dict[str, Any],
    sla: dict[str, Any],
    zones: list[str],
) -> dict[str, Any]:
    zone = zones[0] if zones else "the Vijayawada telecom cluster"
    sev = executive.get("business_impact_severity", "moderate")
    trend = executive.get("trend", "stable")
    qos = float((metrics.get("risk_by_agent") or {}).get("qos_monitor") or 0)
    churn = float((metrics.get("risk_by_agent") or {}).get("churn_prediction") or 0)
    comp = sla.get("overall_compliance")
    try:
        comp_f = float(comp) if comp is not None else 94.0
    except (TypeError, ValueError):
        comp_f = 94.0

    if qos >= 30 and churn >= 28 and comp_f < 94:
        headline = (
            f"Cross-agent intelligence indicates increasing operational instability within {zone}. "
            f"QoS degradation patterns are correlated with elevated churn exposure and SLA non-compliance trajectories."
        )
    elif sev == "severe":
        headline = (
            f"Executive posture: severe business impact detected across {zone} — multi-agent escalation converging on "
            f"recovery and assurance workstreams."
        )
    else:
        headline = (
            f"Unified AI assessment: {sev.title()} operational posture in {zone} with {trend.replace('_', ' ')} trend; "
            f"agents coordinating on assurance and experience preservation."
        )

    posture = (
        f"Operational risk score {executive.get('operational_risk_score', 0)} with "
        f"{executive.get('open_incident_tickets', 0)} open incident tickets. "
        f"Agent agreement strength {consensus.get('agreement_strength', 0) * 100:.0f}%."
    )

    outlook = (
        f"Business churn exposure model {executive.get('estimated_churn_exposure_pct', 0)}%; "
        f"SLA compliance {comp_f:.1f}%. Stabilization hinges on QoS relief and backlog clearance."
    )

    attention = []
    if qos >= 28:
        attention.append("QoS and transport remediation in degraded cells")
    if churn >= 30:
        attention.append("Retention plays for high-CLV cohorts under experience stress")
    if float(sla.get("estimated_penalty") or 0) > 0 or comp_f < 93:
        attention.append("SLA governance and penalty containment")
    if float((metrics.get("risk_by_agent") or {}).get("fraud_detection") or 0) >= 32:
        attention.append("Fraud containment and revenue assurance alignment")
    if not attention:
        attention.append("Preventive capacity and KPI patrol")

    stab = (
        "Stabilization outlook improves with executed recovery playbooks and clearing critical alarms; "
        f"unified decision confidence {consensus.get('unified_decision_confidence', 0) * 100:.0f}%."
    )

    return {
        "headline": headline,
        "operational_posture": posture,
        "business_risk_outlook": outlook,
        "executive_attention_areas": attention[:5],
        "stabilization_outlook": stab,
    }


def build_orchestration_meta(
    states: dict[str, dict[str, Any]],
    unified: dict[str, Any],
    edge_count: int,
) -> dict[str, Any]:
    active = [a["id"] for a in states.values() if a["contributing"]]
    active.sort(key=lambda i: -states[i]["activity_score"])
    return {
        "active_agent_count": len(active),
        "total_agents": len(AGENT_REGISTRY),
        "pulse_agent_ids": active[:4],
        "synthesis_stage": unified.get("synthesis_stage", "converging"),
        "collaboration_pathways": edge_count,
    }


def apply_negotiation_to_incidents(
    incidents: list[dict[str, Any]],
    states: dict[str, dict[str, Any]],
    metrics: dict[str, Any],
    sla: dict[str, Any],
) -> list[dict[str, Any]]:
    rb = metrics.get("risk_by_agent") or {}
    qos = float(rb.get("qos_monitor") or 0)
    churn = float(rb.get("churn_prediction") or 0)
    rev = float(rb.get("revenue_leakage") or 0)
    fraud = float(rb.get("fraud_detection") or 0)
    comp = sla.get("overall_compliance")
    try:
        comp_f = float(comp) if comp is not None else 94.0
    except (TypeError, ValueError):
        comp_f = 94.0

    out = []
    for it in incidents:
        boost = 0.0
        reasons: list[str] = []
        agent = str(it.get("agent_type") or "")
        msg = (it.get("message") or "").lower()

        if churn >= 34 and ("qos" in msg or agent == "qos_monitor"):
            boost += 8
            reasons.append("churn–QoS negotiation +8")
        if comp_f < 92.5 and ("network" in msg or "ran" in msg or agent == "network_anomaly"):
            boost += 10
            reasons.append("SLA–network negotiation +10")
        if rev >= 30 and (agent == "fraud_detection" or "fraud" in msg):
            boost += 12
            reasons.append("revenue–fraud negotiation +12")
        if states.get("sla_compliance", {}).get("escalation_active") and "sla" in msg:
            boost += 6
            reasons.append("SLA agent escalation +6")
        if states.get("churn_prevention", {}).get("activity_score", 0) >= 45 and agent == "churn_prediction":
            boost += 5
            reasons.append("churn agent emphasis +5")

        new_score = min(100, float(it.get("autonomous_priority_score") or it.get("priority_score") or 0) + boost)
        tier = score_to_priority_tier(new_score)
        item = {
            **it,
            "autonomous_priority_score": round(new_score, 1),
            "ai_priority_level": tier,
            "negotiation_adjustment": round(boost, 1),
            "negotiation_notes": reasons,
        }
        out.append(item)

    out.sort(key=lambda x: (-x["autonomous_priority_score"], -x.get("priority_confidence", 0)))
    return out


def build_multi_agent_orchestration_payload(
    metrics: dict[str, Any],
    tower_rows: list[dict[str, Any]],
    alerts: list[Alert],
    sla: dict[str, Any],
    executive: dict[str, Any],
    churn_v: dict[str, Any],
    qos_v: dict[str, Any],
    vel: dict[str, Any],
    open_tickets: int,
) -> dict[str, Any]:
    states = compute_agent_states(
        metrics, tower_rows, alerts, sla, churn_v, qos_v, vel, open_tickets
    )
    edges = build_collaboration_edges(states, metrics, alerts, sla)
    consensus = compute_consensus(states)
    consensus_details = build_consensus_details(states, consensus)
    zones = [
        z["zone"]
        for z in executive.get("service_degradation_zones") or []
        if z.get("zone")
    ]
    if not zones:
        zones = ["South Zone access ring", "Vijayawada telecom cluster"]

    unified = build_unified_operational_decision(states, edges, metrics, executive, sla, zones)
    executive_summary = build_executive_ai_summary(states, consensus, metrics, executive, sla, zones)
    meta = build_orchestration_meta(states, unified, len(edges))

    return {
        "agents": list(states.values()),
        "collaboration_edges": edges,
        "consensus": consensus,
        "consensus_details": consensus_details,
        "unified_decision": unified,
        "executive_ai_summary": executive_summary,
        "orchestration_meta": meta,
    }
