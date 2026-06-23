"""
Executive AI Copilot — grounded in validated PredictionService evidence.

Flow:
  Question
    ↓
  build_command_center_snapshot (prediction_service + validation_service)
    ↓
  _build_grounding_context — executive risk, churn, forecasts, revenue, consensus
    ↓
  LLM or rule engine (explain only — no invented numbers)
    ↓
  Response with provenance + grounded_evidence (source, confidence, timestamp)

The LLM MAY:  explain · summarize · recommend · contextualize
The LLM MUST NOT: invent probabilities, risk scores, revenue figures, or consensus values.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ── Intent labels ────────────────────────────────────────────── #
INTENT_BRIEFING        = "executive_briefing"
INTENT_RISK            = "operational_risk"
INTENT_CHURN_EXPOSURE  = "churn_exposure"
INTENT_FORECASTS       = "forecasts"
INTENT_REVENUE_IMPACT  = "revenue_impact"
INTENT_CONSENSUS       = "consensus"
INTENT_CLUSTER         = "unstable_cluster"
INTENT_QOS             = "qos_cause"
INTENT_SUBSCRIBERS     = "subscriber_risk"
INTENT_BUSINESS_IMPACT = "business_impact"
INTENT_EXEC_INCIDENTS  = "exec_incidents"
INTENT_RECOVERY        = "recovery_stabilization"
INTENT_GENERAL         = "general_overview"

TOPIC_EXECUTIVE_RISK   = "executive_risk"
TOPIC_CHURN_EXPOSURE   = "churn_exposure"
TOPIC_FORECASTS        = "forecasts"
TOPIC_REVENUE_IMPACT   = "revenue_impact"
TOPIC_CONSENSUS        = "consensus"
TOPIC_GENERAL          = "general"

_DOMAIN_PRETTY = {
    "churn":           "churn risk",
    "fraud":           "fraud risk",
    "congestion":      "network congestion",
    "revenue_leakage": "revenue leakage",
    "tower_failure":   "tower failure",
}


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 1 — FactSheet extraction                               #
# ═══════════════════════════════════════════════════════════════ #

def _extract_fact_sheet(snapshot: dict[str, Any]) -> dict[str, Any]:
    """
    Extract all numbers the Copilot may cite from the snapshot.
    Only data from domain_predictions (ML + validated) and real operational
    measurements is included.  risk_by_agent averages are deliberately
    excluded to prevent grounding in rule-based legacy scores.
    """
    dp  = snapshot.get("domain_predictions") or {}
    ex  = snapshot.get("executive_risk") or {}
    met = snapshot.get("metrics_summary") or {}

    # Domains that expose SHAP top_reasons (stored in prediction.details)
    _EXPLAINABLE_DOMAINS = frozenset({"churn", "congestion"})

    domains: dict[str, dict[str, Any]] = {}
    for name in ("churn", "fraud", "congestion", "revenue_leakage", "tower_failure"):
        pred    = dp.get(name) or {}
        val     = pred.get("validation") or {}
        entity  = pred.get("entity") or {}
        details = pred.get("details") or {}
        status  = pred.get("status") or "unavailable"

        # top_reasons: normalised 0-100 SHAP impact list (churn + congestion only)
        top_reasons: list[dict] = []
        if name in _EXPLAINABLE_DOMAINS:
            raw = details.get("top_reasons")
            if isinstance(raw, list):
                top_reasons = [
                    {"feature": r.get("feature", ""), "impact": int(r.get("impact", 0))}
                    for r in raw[:5]
                    if isinstance(r, dict) and r.get("feature")
                ]

        domains[name] = {
            "available":       status not in ("unavailable", "error") and bool(pred),
            "probability":     round(float(pred.get("probability") or 0.0), 4),
            "probability_pct": int(round(float(pred.get("probability") or 0.0) * 100)),
            "risk_level":      pred.get("risk_level") or "UNKNOWN",
            "confidence":      int(pred.get("confidence") or 0),
            "source":          pred.get("source") or "Unavailable",
            "model_version":   pred.get("model_version") or "N/A",
            "status":          status,
            "validated":       bool(val.get("validated")),
            "drivers":         list(pred.get("drivers") or [])[:5],
            "top_reasons":     top_reasons,   # [] for non-explainable domains
            "entity":          entity,
        }

    operational = {
        "active_alerts":     int(met.get("active_alerts") or 0),
        "critical_alerts":   int(met.get("critical_alerts") or 0),
        "drop_rate":         round(float(met.get("drop_rate") or 0.0), 2),
        "avg_quality_score": round(float(met.get("avg_quality_score") or 0.0), 2),
        "total_cdr":         int(met.get("total_records") or 0),
        "total_analyses":    int(met.get("total_analyses") or 0),
    }

    executive = {
        "operational_risk_score":   int(ex.get("operational_risk_score") or 0),
        "churn_exposure_pct":       round(float(ex.get("estimated_churn_exposure_pct") or 0.0), 1),
        "impacted_subscribers":     int(ex.get("impacted_subscribers") or 0),
        "sla_penalty_exposure":     float(ex.get("sla_penalty_exposure") or 0.0),
        "open_tickets":             int(ex.get("open_incident_tickets") or 0),
        "trend":                    str(ex.get("trend") or "stable"),
        "business_impact_severity": str(ex.get("business_impact_severity") or "moderate"),
    }

    return {"domains": domains, "operational": operational, "executive": executive}


def _evidence_sources(fs: dict[str, Any]) -> dict[str, Any]:
    """Return a slim evidence summary — which ML predictions were available/validated."""
    return {
        k: {
            "source":        v["source"],
            "model_version": v["model_version"],
            "confidence":    v["confidence"],
            "validated":     v["validated"],
            "status":        v["status"],
        }
        for k, v in fs["domains"].items()
    }


def _ai_confidence_from_fs(fs: dict[str, Any]) -> float:
    """Derive an overall AI confidence from validated domain predictions."""
    vals = [
        v["confidence"] / 100.0
        for v in fs["domains"].values()
        if v["available"] and v["validated"] and v["confidence"] > 0
    ]
    if not vals:
        return 0.60
    return round(min(0.95, sum(vals) / len(vals)), 2)


def _evidence_item(
    metric: str,
    value: Any,
    *,
    source: str,
    confidence: int | float | None,
    timestamp: str | None,
    validated: bool | None = None,
) -> dict[str, Any]:
    """Single grounded metric — Copilot may cite but not alter these fields."""
    return {
        "metric":     metric,
        "value":      str(value),
        "source":     source,
        "confidence": int(confidence) if confidence is not None else None,
        "timestamp":  timestamp or "",
        "validated":  validated,
    }


def _build_grounding_context(snapshot: dict[str, Any]) -> dict[str, Any]:
    """
    Unified retrieval layer for Copilot grounding.

    All numeric answers must trace to:
      - prediction_service   (domain_predictions)
      - validation_service   (validation blocks on predictions + validation_status)
      - command_center_snapshot (orchestration, forecasts, business sim, executive risk)
    """
    fs = _extract_fact_sheet(snapshot)
    ex = snapshot.get("executive_risk") or {}
    bis = snapshot.get("business_impact_simulation") or {}
    orch = snapshot.get("multi_agent_orchestration") or {}
    dp = snapshot.get("domain_predictions") or {}

    churn_pred = dp.get("churn") or {}
    churn_val = churn_pred.get("validation") or {}

    forecasts: list[dict[str, Any]] = []
    for ins in (snapshot.get("predictive_insights") or [])[:8]:
        prov = ins.get("provenance") or {}
        meta = ins.get("forecast_metadata") or {}
        forecasts.append({
            "id":               ins.get("id"),
            "message":            (ins.get("message") or "")[:220],
            "probability_pct":    ins.get("probability_pct"),
            "confidence":         int(meta.get("confidence_pct") or round((ins.get("confidence") or 0) * 100)),
            "prediction_type":    ins.get("prediction_type"),
            "forecast_origin":    ins.get("forecast_origin") or "heuristic",
            "source":             meta.get("prediction_source") or prov.get("source") or "command_center_snapshot",
            "methodology":        meta.get("forecast_methodology") or "Telemetry Rule Engine",
            "validated":          prov.get("validated"),
            "timestamp":          ins.get("generated_at") or prov.get("generated_at") or snapshot.get("generated_at"),
            "top_drivers":        list(meta.get("top_drivers") or ins.get("drivers") or [])[:4],
        })

    rev_exec = ex.get("revenue_exposure_estimate") or {}
    rev_bis = bis.get("revenue_exposure_estimate") or {}
    revenue_impact = {
        "executive_estimate": rev_exec,
        "simulation_estimate": rev_bis,
        "sla_penalty_exposure": ex.get("sla_penalty_exposure"),
        "churn_exposure_pct": ex.get("estimated_churn_exposure_pct"),
        "impacted_subscribers": ex.get("impacted_subscribers"),
    }

    consensus = orch.get("consensus_details") or {}
    if not consensus:
        cons = orch.get("consensus") or {}
        consensus = {
            "consensus_pct":          round(float(cons.get("agreement_strength") or 0) * 100, 1),
            "unified_confidence_pct": round(float(cons.get("unified_decision_confidence") or 0) * 100, 1),
            "decision":               (orch.get("unified_decision") or {}).get("statement", "")[:120],
            "agents_total":           len(orch.get("agents") or []),
            "source":                 "command_center_snapshot",
            "timestamp":              snapshot.get("generated_at"),
        }

    return {
        "fact_sheet":            fs,
        "domains":               fs["domains"],
        "operational":           fs["operational"],
        "executive":             fs["executive"],
        "executive_risk_full":   ex,
        "contributing_domains":  list(ex.get("contributing_domains") or []),
        "churn_exposure": {
            "executive_churn_exposure_pct": ex.get("estimated_churn_exposure_pct"),
            "impacted_subscribers":         ex.get("impacted_subscribers"),
            "churn_probability_pct":        fs["domains"]["churn"]["probability_pct"],
            "churn_risk_level":             fs["domains"]["churn"]["risk_level"],
            "churn_confidence":             fs["domains"]["churn"]["confidence"],
            "churn_source":                 fs["domains"]["churn"]["source"],
            "churn_model_version":          fs["domains"]["churn"]["model_version"],
            "churn_validated":              bool(churn_val.get("validated")),
            "validation_confidence":        churn_val.get("confidence"),
            "timestamp":                    churn_pred.get("timestamp") or ex.get("timestamp"),
        },
        "forecasts":             forecasts,
        "revenue_impact":        revenue_impact,
        "consensus":             consensus,
        "validation_status":     snapshot.get("validation_status") or {},
        "snapshot_generated_at": snapshot.get("generated_at") or "",
    }


def _resolve_topic(intent: str) -> str:
    mapping = {
        INTENT_RISK:            TOPIC_EXECUTIVE_RISK,
        INTENT_CHURN_EXPOSURE:  TOPIC_CHURN_EXPOSURE,
        INTENT_SUBSCRIBERS:     TOPIC_CHURN_EXPOSURE,
        INTENT_FORECASTS:       TOPIC_FORECASTS,
        INTENT_REVENUE_IMPACT:  TOPIC_REVENUE_IMPACT,
        INTENT_BUSINESS_IMPACT: TOPIC_REVENUE_IMPACT,
        INTENT_CONSENSUS:       TOPIC_CONSENSUS,
    }
    return mapping.get(intent, TOPIC_GENERAL)


def _extract_grounded_evidence(topic: str, ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Build citeable evidence rows for the active topic — no invented values."""
    items: list[dict[str, Any]] = []
    ex_full = ctx.get("executive_risk_full") or {}
    ts = ctx.get("snapshot_generated_at") or ""

    if topic in (TOPIC_EXECUTIVE_RISK, TOPIC_GENERAL):
        items.append(_evidence_item(
            "Operational risk score",
            f"{ctx['executive']['operational_risk_score']}/100",
            source="prediction_service",
            confidence=ex_full.get("confidence") or ctx["executive"]["operational_risk_score"],
            timestamp=ex_full.get("timestamp") or ts,
            validated=all(d.get("validated") for d in ctx.get("contributing_domains") or []) or None,
        ))
        for dom in ctx.get("contributing_domains") or []:
            items.append(_evidence_item(
                f"{dom.get('domain', '').replace('_', ' ').title()} contribution",
                f"{dom.get('contribution')}% (prob {round(float(dom.get('probability') or 0) * 100)}%)",
                source="prediction_service",
                confidence=dom.get("confidence"),
                timestamp=ex_full.get("timestamp") or ts,
                validated=dom.get("validated"),
            ))

    if topic in (TOPIC_CHURN_EXPOSURE, TOPIC_GENERAL):
        ce = ctx.get("churn_exposure") or {}
        items.append(_evidence_item(
            "Executive churn exposure",
            f"{ce.get('executive_churn_exposure_pct')}%",
            source="prediction_service",
            confidence=ce.get("validation_confidence") or ce.get("churn_confidence"),
            timestamp=ce.get("timestamp") or ts,
            validated=ce.get("churn_validated"),
        ))
        items.append(_evidence_item(
            "Churn ML probability",
            f"{ce.get('churn_probability_pct')}% ({ce.get('churn_risk_level')})",
            source="prediction_service",
            confidence=ce.get("churn_confidence"),
            timestamp=ce.get("timestamp") or ts,
            validated=ce.get("churn_validated"),
        ))
        items.append(_evidence_item(
            "Impacted subscribers (24h)",
            f"{ce.get('impacted_subscribers', 0):,}",
            source="command_center_snapshot",
            confidence=ce.get("churn_confidence"),
            timestamp=ts,
        ))

    if topic in (TOPIC_FORECASTS, TOPIC_GENERAL):
        for fc in (ctx.get("forecasts") or [])[:5]:
            items.append(_evidence_item(
                f"Forecast {fc.get('id') or 'insight'}",
                f"{fc.get('probability_pct')}% — {(fc.get('message') or '')[:80]}",
                source="prediction_service" if fc.get("forecast_origin") == "ml" else "command_center_snapshot",
                confidence=fc.get("confidence"),
                timestamp=fc.get("timestamp") or ts,
                validated=fc.get("validated"),
            ))

    if topic in (TOPIC_REVENUE_IMPACT, TOPIC_GENERAL):
        rev = ctx.get("revenue_impact") or {}
        sim = rev.get("simulation_estimate") or {}
        if sim.get("display_inr"):
            items.append(_evidence_item(
                sim.get("label") or "Estimated revenue exposure",
                sim.get("display_inr"),
                source="command_center_snapshot",
                confidence=ctx["executive"].get("operational_risk_score"),
                timestamp=ts,
            ))
        exec_rev = rev.get("executive_estimate") or {}
        if exec_rev.get("display_inr"):
            items.append(_evidence_item(
                exec_rev.get("label") or "Executive revenue at risk",
                exec_rev.get("display_inr"),
                source="prediction_service",
                confidence=ex_full.get("confidence"),
                timestamp=ex_full.get("timestamp") or ts,
            ))
        if rev.get("sla_penalty_exposure") is not None:
            items.append(_evidence_item(
                "SLA penalty exposure",
                f"₹{float(rev.get('sla_penalty_exposure') or 0):,.0f}",
                source="command_center_snapshot",
                confidence=ex_full.get("confidence"),
                timestamp=ts,
            ))

    if topic in (TOPIC_CONSENSUS, TOPIC_GENERAL):
        cons = ctx.get("consensus") or {}
        if cons.get("consensus_pct") is not None:
            items.append(_evidence_item(
                "Multi-agent consensus",
                f"{cons.get('consensus_pct')}% — {cons.get('decision', '')[:80]}",
                source="command_center_snapshot",
                confidence=cons.get("unified_confidence_pct"),
                timestamp=cons.get("timestamp") or ts,
            ))
        if cons.get("agents_agreeing") is not None:
            items.append(_evidence_item(
                "Agents agreeing",
                f"{cons.get('agents_agreeing')}/{cons.get('agents_total')}",
                source="command_center_snapshot",
                confidence=cons.get("unified_confidence_pct"),
                timestamp=cons.get("timestamp") or ts,
            ))

    # ValidationService section status for the topic
    val_map = {
        TOPIC_EXECUTIVE_RISK:  "detection",
        TOPIC_FORECASTS:       "forecast",
        TOPIC_CONSENSUS:       "coordination",
        TOPIC_REVENUE_IMPACT:  "impact",
        TOPIC_CHURN_EXPOSURE:  "detection",
    }
    section_id = val_map.get(topic)
    if section_id:
        sections = (ctx.get("validation_status") or {}).get("sections") or []
        sec = next((s for s in sections if s.get("section") == section_id), None)
        if sec:
            items.append(_evidence_item(
                f"Validation ({sec.get('label')})",
                "Yes" if sec.get("validated") else "No",
                source="validation_service",
                confidence=sec.get("confidence"),
                timestamp=sec.get("last_refresh") or ts,
                validated=bool(sec.get("validated")),
            ))

    return items


def _response_provenance(
    snapshot: dict[str, Any],
    ctx: dict[str, Any],
    topic: str,
) -> dict[str, Any]:
    ex = ctx.get("executive_risk_full") or {}
    val_sections = (ctx.get("validation_status") or {}).get("sections") or []
    topic_section = {
        TOPIC_EXECUTIVE_RISK: "detection",
        TOPIC_CHURN_EXPOSURE: "detection",
        TOPIC_FORECASTS:      "forecast",
        TOPIC_CONSENSUS:      "coordination",
        TOPIC_REVENUE_IMPACT: "impact",
    }.get(topic)
    sec = next((s for s in val_sections if s.get("section") == topic_section), None) if topic_section else None
    conf = (
        (sec or {}).get("confidence")
        or ex.get("confidence")
        or int(_ai_confidence_from_fs(ctx["fact_sheet"]) * 100)
    )
    return {
        "source":     "command_center_snapshot",
        "confidence": int(conf),
        "timestamp":  snapshot.get("generated_at") or ctx.get("snapshot_generated_at") or "",
        "services":   ["prediction_service", "validation_service", "command_center_snapshot"],
        "topic":      topic,
    }


def _wrap_copilot_response(
    synth: dict[str, Any],
    snapshot: dict[str, Any],
    ctx: dict[str, Any],
    intent: str,
    *,
    llm_used: bool,
    briefing: bool = False,
) -> dict[str, Any]:
    topic = _resolve_topic(intent)
    fs = ctx["fact_sheet"]
    return {
        **synth,
        "ai_confidence_level":    _ai_confidence_from_fs(fs),
        "follow_up_suggestions":  synth.get("follow_up_suggestions")
                                  or _follow_ups_from_fs(fs, snapshot, intent),
        "query_intent":           intent,
        "llm_used":               llm_used,
        "evidence_sources":       _evidence_sources(fs),
        "grounded_evidence":      _extract_grounded_evidence(topic, ctx),
        "provenance":             _response_provenance(snapshot, ctx, topic),
        "grounding_policy":       "explain_only",
    }


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 2 — Intent classification                              #
# ═══════════════════════════════════════════════════════════════ #

def _classify_intent(message: str) -> str:
    q = (message or "").lower().strip()
    if not q:
        return INTENT_GENERAL
    if any(x in q for x in ("executive briefing", "generate briefing", "boardroom",
                             "briefing mode", "full briefing")):
        return INTENT_BRIEFING
    if any(x in q for x in ("consensus", "agent agreement", "agents agree", "multi-agent vote",
                             "orchestration consensus", "unified decision")):
        return INTENT_CONSENSUS
    if any(x in q for x in ("forecast", "forecasts", "predictive", "escalation intelligence",
                             "forward model", "horizon")):
        return INTENT_FORECASTS
    if any(x in q for x in ("revenue impact", "revenue exposure", "revenue at risk",
                             "revenue exposure", "financial exposure")):
        return INTENT_REVENUE_IMPACT
    if any(x in q for x in ("churn exposure", "churn risk exposure", "subscriber churn")):
        return INTENT_CHURN_EXPOSURE
    if "recovery" in q and ("stabil" in q or "probability" in q or "highest" in q):
        return INTENT_RECOVERY
    if "subscriber" in q and ("risk" in q or "at risk" in q):
        return INTENT_SUBSCRIBERS
    if ("executive attention" in q
            or ("immediate" in q and "incident" in q)
            or ("executive" in q and "incident" in q and ("attention" in q or "priorit" in q))):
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
    if "executive risk" in q or "operational risk" in q or ("risk" in q and ("increas" in q or "why" in q or "elevated" in q)):
        return INTENT_RISK
    if "why" in q and "risk" in q:
        return INTENT_RISK
    return INTENT_GENERAL


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 3 — Prompt builders                                    #
# ═══════════════════════════════════════════════════════════════ #

def _fact_sheet_text(ctx: dict[str, Any]) -> str:
    """Render grounding context as plain text for the LLM prompt."""
    fs = ctx["fact_sheet"]
    d  = fs["domains"]
    op = fs["operational"]
    ex = fs["executive"]

    LABELS = {
        "churn":           "CHURN RISK",
        "fraud":           "FRAUD RISK",
        "congestion":      "CONGESTION",
        "revenue_leakage": "REVENUE LEAKAGE",
        "tower_failure":   "TOWER FAILURE",
    }

    lines: list[str] = ["### ML DOMAIN PREDICTIONS (PredictionService + ValidationService)"]
    for key, label in LABELS.items():
        p = d[key]
        if not p["available"]:
            lines.append(f"{label}: unavailable (no model data)")
            continue
        flag = "validated" if p["validated"] else "NOT validated"
        drivers = ("; ".join(p["drivers"]) if p["drivers"] else "-")
        lines.append(
            f"{label}: {p['probability_pct']}% probability | {p['risk_level']} | "
            f"confidence {p['confidence']}% | {p['source']} {p['model_version']} | {flag}\n"
            f"  Drivers: {drivers}"
        )

    lines += [
        "",
        "### EXECUTIVE RISK (command_center_snapshot / prediction_service)",
        f"  Composite risk score: {ex['operational_risk_score']}/100  Trend: {ex['trend']}",
        f"  Churn exposure: {ex['churn_exposure_pct']}%  Impacted subscribers (24h): {ex['impacted_subscribers']:,}",
        f"  SLA penalty exposure: Rs.{ex['sla_penalty_exposure']:,.0f}  Open tickets: {ex['open_tickets']}",
    ]

    ce = ctx.get("churn_exposure") or {}
    lines += [
        "",
        "### CHURN EXPOSURE (prediction_service)",
        f"  Executive churn exposure: {ce.get('executive_churn_exposure_pct')}%",
        f"  Churn ML: {ce.get('churn_probability_pct')}% ({ce.get('churn_risk_level')}) "
        f"confidence {ce.get('churn_confidence')}% validated={ce.get('churn_validated')}",
    ]

    lines += ["", "### FORECASTS (command_center_snapshot)"]
    for fc in (ctx.get("forecasts") or [])[:5]:
        lines.append(
            f"  [{fc.get('id')}] {fc.get('probability_pct')}% | {fc.get('methodology')} | "
            f"conf {fc.get('confidence')}% | {(fc.get('message') or '')[:100]}"
        )
    if not ctx.get("forecasts"):
        lines.append("  No active forecasts in snapshot.")

    rev = ctx.get("revenue_impact") or {}
    sim = rev.get("simulation_estimate") or {}
    lines += [
        "",
        "### REVENUE IMPACT (command_center_snapshot)",
        f"  Simulation exposure: {sim.get('display_inr') or 'N/A'}",
        f"  SLA penalty: Rs.{float(rev.get('sla_penalty_exposure') or 0):,.0f}",
    ]

    cons = ctx.get("consensus") or {}
    lines += [
        "",
        "### CONSENSUS (command_center_snapshot)",
        f"  Consensus: {cons.get('consensus_pct')}% | Decision: {(cons.get('decision') or '')[:100]}",
        f"  Agents agreeing: {cons.get('agents_agreeing')}/{cons.get('agents_total')}",
    ]

    lines += [
        "",
        "### OPERATIONAL METRICS (real-time CDR/network measurements)",
        f"  Active alerts: {op['active_alerts']}  Critical: {op['critical_alerts']}",
        f"  Call drop rate: {op['drop_rate']}%  Mean call quality: {op['avg_quality_score']}",
    ]
    return "\n".join(lines)


def _build_system_prompt(grounding_block: str) -> str:
    return (
        "You are the TelCortex AI Executive Copilot — a strategic advisor for a telecom operator.\n\n"
        "## GROUNDING RULES — STRICTLY ENFORCED\n"
        "All numbers MUST come from prediction_service, validation_service, or command_center_snapshot.\n"
        "You MUST NOT invent, estimate, or alter ANY of these values:\n"
        "  • Probability or risk score (%)\n"
        "  • Confidence level (%)\n"
        "  • Business impact amount (currency or %)\n"
        "  • Subscriber count, alert count, or ticket count\n"
        "  • SLA or penalty figure\n"
        "  • Model version, source name, or consensus percentage\n"
        "  • Forecast probability or revenue exposure figures\n\n"
        "If a domain shows 'unavailable' or 'NOT validated', explicitly say so rather than speculating.\n"
        "You MAY explain what the grounded values mean for the business.\n\n"
        f"{grounding_block}\n\n"
        "## OUTPUT FORMAT\n"
        "Respond ONLY with valid JSON — no markdown fences, no explanation outside JSON:\n"
        "{\n"
        '  "executive_summary": "<2-3 sentences grounded in fact sheet>",\n'
        '  "root_cause_analysis": "<1-2 sentences: primary ML signals driving risk>",\n'
        '  "business_impact": "<1-2 sentences: business/revenue/subscriber implications>",\n'
        '  "stabilization_outlook": "<1 sentence: what resolution looks like>",\n'
        '  "recommended_actions": ["<action 1>", "<action 2>", "<action 3>"]\n'
        "}"
    )


def _build_user_prompt(message: str, intent: str, snapshot: dict[str, Any]) -> str:
    inc = snapshot.get("incident_intelligence") or []
    top_inc = (inc[0].get("message") or "")[:200] if inc else "No active incidents."
    bis = snapshot.get("business_impact_simulation") or {}
    bis_note = (bis.get("narrative") or "")[:250]

    lines = [
        f"Operator question: {message}",
        "",
        "Supporting context (use only for recommendations, never for numbers):",
        f"  Top active incident: {top_inc}",
    ]
    if bis_note:
        lines.append(f"  Business simulation narrative: {bis_note}")
    lines.append(f"  Query intent: {intent}")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 4 — LLM call (with graceful fallback)                  #
# ═══════════════════════════════════════════════════════════════ #

def _try_llm(system: str, user: str) -> dict[str, Any] | None:
    """
    Attempt LLM generation via configured provider (Ollama / OpenRouter).
    Returns a parsed dict on success, None on any failure.
    Never raises — errors are logged and swallowed.
    """
    try:
        from flask import current_app
        from app.services.llm.provider_factory import get_llm_provider

        provider = get_llm_provider(current_app.config)
        raw = provider.generate(system, user)

        # Find first JSON object in the response (Ollama already strips think-blocks)
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            logger.warning("[COPILOT-LLM] Response contained no JSON — falling back. Preview: %s", raw[:200])
            return None

        parsed: dict[str, Any] = json.loads(match.group())
        required = {"executive_summary", "root_cause_analysis", "business_impact",
                    "stabilization_outlook", "recommended_actions"}
        missing = required - parsed.keys()
        if missing:
            logger.warning("[COPILOT-LLM] JSON missing keys %s — falling back", missing)
            return None

        logger.info("[COPILOT-LLM] LLM response parsed successfully via provider=%s", provider.name())
        return parsed

    except ImportError:
        logger.debug("[COPILOT-LLM] No Flask app context — skipping LLM")
    except Exception as exc:
        logger.warning("[COPILOT-LLM] Call failed (%s: %s) — using rule-based fallback",
                       type(exc).__name__, exc)

    return None


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 5 — Rule-based fallback (FactSheet values only)        #
# ═══════════════════════════════════════════════════════════════ #

def _rule_based_response(
    ctx: dict[str, Any],
    snapshot: dict[str, Any],
    intent: str,
) -> dict[str, Any]:
    """
    Produce a structured answer using ONLY grounding context values.
    All numbers come from prediction_service, validation_service, or command_center_snapshot.
    """
    fs  = ctx["fact_sheet"]
    d   = fs["domains"]
    ex  = fs["executive"]
    op  = fs["operational"]
    inc = snapshot.get("incident_intelligence") or []
    acts = snapshot.get("recommended_actions") or []
    bis  = snapshot.get("business_impact_simulation") or {}
    orch = snapshot.get("multi_agent_orchestration") or {}
    unified = (orch.get("unified_decision") or {}).get("statement") or ""

    churn = d["churn"]
    fraud = d["fraud"]
    cong  = d["congestion"]
    rev   = d["revenue_leakage"]
    tower = d["tower_failure"]

    avail = {k: v for k, v in d.items() if v["available"]}
    top_k = max(avail, key=lambda k: avail[k]["probability"]) if avail else None
    top   = d[top_k] if top_k else None

    ce = ctx.get("churn_exposure") or {}
    cons = ctx.get("consensus") or {}
    rev_imp = ctx.get("revenue_impact") or {}
    sim_rev = rev_imp.get("simulation_estimate") or {}

    if intent == INTENT_CHURN_EXPOSURE:
        exec_summary = (
            f"Executive churn exposure is {ce.get('executive_churn_exposure_pct')}% "
            f"with {ce.get('impacted_subscribers', 0):,} impacted subscribers (24h window). "
            f"Churn ML model: {ce.get('churn_probability_pct')}% probability "
            f"({ce.get('churn_risk_level')}, source: {ce.get('churn_source')} "
            f"{ce.get('churn_model_version')}, confidence {ce.get('churn_confidence')}%)."
        )
        val_note = "validated" if ce.get("churn_validated") else "not validated by ValidationService"
        root = (
            f"Churn signal is {val_note}. "
            f"Drivers: {'; '.join(churn['drivers']) if churn['drivers'] else 'see ML detail'}. "
            f"Congestion adds {cong['probability_pct']}% network-layer pressure."
        )

    elif intent == INTENT_FORECASTS:
        forecasts = ctx.get("forecasts") or []
        if forecasts:
            top_fc = max(forecasts, key=lambda f: int(f.get("probability_pct") or 0))
            exec_summary = (
                f"{len(forecasts)} active forecast(s) in Command Center snapshot. "
                f"Highest probability: {top_fc.get('probability_pct')}% "
                f"({top_fc.get('methodology')}, confidence {top_fc.get('confidence')}%). "
                f"{(top_fc.get('message') or '')[:160]}"
            )
            root = "; ".join(
                f"{f.get('id')}: {f.get('probability_pct')}% ({f.get('forecast_origin')})"
                for f in forecasts[:4]
            )
        else:
            exec_summary = "No predictive forecasts in the current Command Center snapshot."
            root = "Forecast panel is empty — awaiting telemetry or ML model refresh."

    elif intent == INTENT_REVENUE_IMPACT:
        exposure = sim_rev.get("display_inr") or "N/A"
        exec_summary = (
            bis.get("narrative")
            or (
                f"Estimated revenue exposure (simulation): {exposure}. "
                f"Churn exposure: {ex['churn_exposure_pct']}% · "
                f"Impacted subscribers: {ex['impacted_subscribers']:,} · "
                f"SLA penalty: Rs.{ex['sla_penalty_exposure']:,.0f}."
            )
        )
        root = (
            f"Revenue leakage model: {rev['probability_pct']}% ({rev['source']}) · "
            f"Fraud model: {fraud['probability_pct']}% ({fraud['source']}). "
            f"All figures sourced from command_center_snapshot — estimates, not billing data."
        )

    elif intent == INTENT_CONSENSUS:
        exec_summary = (
            f"Multi-agent consensus: {cons.get('consensus_pct')}% agreement "
            f"({cons.get('agents_agreeing')}/{cons.get('agents_total')} agents). "
            f"Unified confidence: {cons.get('unified_confidence_pct')}%. "
            f"Decision posture: {(cons.get('decision') or unified or 'Awaiting synthesis')[:180]}."
        )
        root = (
            f"Consensus derived from live orchestration in command_center_snapshot. "
            f"Fraud: {fraud['probability_pct']}% · Congestion: {cong['probability_pct']}% · "
            f"Churn: {churn['probability_pct']}% inform agent votes."
        )

    elif intent == INTENT_RISK:
        exec_summary = (
            f"Operational risk composite is {ex['operational_risk_score']}/100 "
            f"({ex['trend']} trend, {ex['business_impact_severity']} severity). "
        )
        if top:
            exec_summary += (
                f"Leading ML signal: {_DOMAIN_PRETTY.get(top_k or '', top_k or '')} "
                f"at {top['probability_pct']}% ({top['risk_level']}, "
                f"source: {top['source']} {top['model_version']})."
            )
        root = (
            f"Domain breakdown — Fraud: {fraud['probability_pct']}% · "
            f"Tower failure: {tower['probability_pct']}% · "
            f"Congestion: {cong['probability_pct']}% · "
            f"Revenue leakage: {rev['probability_pct']}% · "
            f"Churn: {churn['probability_pct']}%. "
            f"Alert pressure: {op['active_alerts']} active ({op['critical_alerts']} critical)."
        )

    elif intent == INTENT_SUBSCRIBERS:
        exec_summary = (
            f"High-risk subscriber exposure (24 h model): {ex['impacted_subscribers']:,} subscribers. "
            f"Churn ML model: {churn['probability_pct']}% probability "
            f"({churn['risk_level']}, {churn['source']}, confidence {churn['confidence']}%)."
        )
        drivers_str = "; ".join(churn["drivers"]) if churn["drivers"] else "see ML model detail"
        root = (
            f"Churn pressure: {drivers_str}. "
            f"Congestion model adds {cong['probability_pct']}% network-layer pressure."
        )

    elif intent == INTENT_CLUSTER:
        zones = (snapshot.get("executive_risk") or {}).get("service_degradation_zones") or []
        sev_rank = {"critical": 3, "warning": 2, "healthy": 1}
        worst_zones = sorted(zones, key=lambda z: -sev_rank.get((z.get("health") or "").lower(), 0))
        if worst_zones:
            z = worst_zones[0]
            exec_summary = (
                f"Most stressed footprint: {z.get('zone')} (cell {z.get('tower_id')}, "
                f"health: {z.get('health')}). "
                f"Tower failure ML model: {tower['probability_pct']}% ({tower['source']})."
            )
        else:
            exec_summary = (
                f"No degraded clusters in current rollup. "
                f"Tower failure model: {tower['probability_pct']}% — within normal range."
            )
        root = (
            f"Network congestion model: {cong['probability_pct']}% · "
            f"Tower failure model: {tower['probability_pct']}%."
        )

    elif intent == INTENT_QOS:
        exec_summary = (
            f"Call drop rate: {op['drop_rate']}% · Mean call quality: {op['avg_quality_score']} (CDR). "
            f"Congestion ML model: {cong['probability_pct']}% probability ({cong['source']})."
        )
        root = (
            f"Primary contributors: congestion probability {cong['probability_pct']}%, "
            f"call drop/quality degradation from live CDR telemetry, "
            f"tower failure exposure {tower['probability_pct']}%."
        )

    elif intent == INTENT_BUSINESS_IMPACT:
        exec_summary = (
            bis.get("narrative")
            or (
                f"Churn exposure: {ex['churn_exposure_pct']}% · "
                f"Impacted subscribers: {ex['impacted_subscribers']:,} · "
                f"SLA penalty exposure: ₹{ex['sla_penalty_exposure']:,.0f}."
            )
        )
        root = (
            f"Revenue leakage model: {rev['probability_pct']}% ({rev['source']}) · "
            f"Fraud model: {fraud['probability_pct']}% ({fraud['source']})."
        )

    elif intent == INTENT_EXEC_INCIDENTS:
        p1s = [i for i in inc if (i.get("ai_priority_level") or "") == "P1"]
        top_inc = p1s or inc[:4]
        lines = [
            f"{i.get('ai_priority_level', 'P?')}: {(i.get('message') or '')[:100]}"
            for i in top_inc
        ]
        exec_summary = "Incidents requiring executive visibility: " + (
            "; ".join(lines) or "None above autonomous P2 threshold."
        )
        root = (
            f"Backed by ML signals — Fraud: {fraud['probability_pct']}% · "
            f"Congestion: {cong['probability_pct']}%."
        )

    elif intent == INTENT_RECOVERY:
        imm  = [a for a in acts if a.get("strategy_tier") == "immediate"]
        pool = imm or acts
        best = max(pool, key=lambda a: float(a.get("confidence") or 0)) if pool else None
        if best:
            exec_summary = (
                f"Highest-confidence recovery path: «{best.get('title')}» "
                f"({float(best.get('confidence') or 0) * 100:.0f}% strategy confidence, "
                f"{best.get('deploy_window')} window)."
            )
            root = (best.get("rationale") or "") + " Stabilization tied to resolution of top ML risk signals."
        else:
            exec_summary = "No ranked recovery actions queued — posture is stable or awaiting telemetry."
            root = (
                f"Top ML signal: {_DOMAIN_PRETTY.get(top_k or '', 'N/A')} "
                f"at {top['probability_pct'] if top else 0}%."
            )

    else:  # INTENT_GENERAL
        exec_summary = (
            unified
            or (
                f"Unified posture: risk {ex['operational_risk_score']}/100 · "
                f"severity {ex['business_impact_severity']} · trend {ex['trend']}."
            )
        )
        root = (
            f"ML signals — Churn: {churn['probability_pct']}% · "
            f"Fraud: {fraud['probability_pct']}% · "
            f"Congestion: {cong['probability_pct']}% · "
            f"Revenue leakage: {rev['probability_pct']}% · "
            f"Tower failure: {tower['probability_pct']}%."
        )

    # Business impact paragraph
    biz = (
        bis.get("narrative")
        or (
            f"Operational risk {ex['operational_risk_score']}/100 · "
            f"churn exposure {ex['churn_exposure_pct']}% · "
            f"SLA penalty ₹{ex['sla_penalty_exposure']:,.0f}."
        )
    )

    # Recommended actions list (from orchestration + recommended_actions)
    summ_block = (orch.get("executive_ai_summary") or {})
    actions_list: list[str] = []
    for a in (summ_block.get("executive_attention_areas") or []):
        actions_list.append(str(a))
    for act in acts[:4]:
        title = act.get("title")
        if title:
            tier = act.get("strategy_tier") or act.get("priority_tier") or ""
            actions_list.append(f"{title}" + (f" ({tier})" if tier else ""))
    seen: set[str] = set()
    actions_list = [x for x in actions_list if not (x in seen or seen.add(x))]  # type: ignore[func-returns-value]
    actions_list = actions_list[:5]

    # Stabilization outlook
    stab = (summ_block.get("stabilization_outlook") or "")
    if not stab:
        pred = snapshot.get("predictive_insights") or []
        stab = (
            f"Forward model: {pred[0].get('message', '')[:200]}"
            if pred
            else "Stabilization tied to execution of prioritized recovery workstreams."
        )

    return {
        "executive_summary":            exec_summary.strip(),
        "root_cause_analysis":          root.strip(),
        "business_impact":              biz.strip(),
        "stabilization_outlook":        stab.strip(),
        "recommended_executive_actions": actions_list,
    }


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 6 — Follow-up suggestions (FactSheet-grounded)         #
# ═══════════════════════════════════════════════════════════════ #

def _follow_ups_from_fs(
    fs: dict[str, Any],
    snapshot: dict[str, Any],
    intent: str,
) -> list[str]:
    d   = fs["domains"]
    ex  = fs["executive"]
    sug = []

    if d["churn"]["probability_pct"] >= 28:
        sug.append("Would you like to review churn exposure trends in degraded zones?")
    if d["congestion"]["probability_pct"] >= 26:
        sug.append("Shall I detail congestion drivers and transport hypotheses for the worst cells?")
    if d["tower_failure"]["probability_pct"] >= 30:
        sug.append("Generate a tower failure risk prioritization briefing?")
    if d["fraud"]["probability_pct"] >= 25:
        sug.append("Review fraud signal detail and recommended isolation actions?")

    zones = (snapshot.get("executive_risk") or {}).get("service_degradation_zones") or []
    worst = next(
        (z for z in sorted(zones, key=lambda x: {"critical": 3, "warning": 2}.get((x.get("health") or "").lower(), 0), reverse=True)),
        None
    )
    if worst:
        sug.append(f"Generate recovery prioritization briefing for {worst.get('zone')}?")

    if not sug:
        sug.append("Generate a full executive briefing for leadership review?")
        sug.append("Which incidents currently drive the highest autonomous priority score?")

    if intent != INTENT_BRIEFING:
        sug.append("Run executive briefing mode with boardroom-ready formatting?")

    return sug[:4]


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 7 — Executive Briefing                                 #
# ═══════════════════════════════════════════════════════════════ #

def build_executive_briefing(snapshot: dict[str, Any]) -> dict[str, Any]:
    """
    Full boardroom-ready briefing.  Numbers sourced exclusively from grounding context.
    LLM is attempted for natural-language sections; rule engine fallback applies.
    """
    ctx   = _build_grounding_context(snapshot)
    fs    = ctx["fact_sheet"]
    d     = fs["domains"]
    ex    = fs["executive"]
    op    = fs["operational"]
    conf  = _ai_confidence_from_fs(fs)

    churn = d["churn"]
    fraud = d["fraud"]
    cong  = d["congestion"]
    rev   = d["revenue_leakage"]
    tower = d["tower_failure"]

    inc    = snapshot.get("incident_intelligence") or []
    acts   = snapshot.get("recommended_actions") or []
    bis    = snapshot.get("business_impact_simulation") or {}
    orch   = snapshot.get("multi_agent_orchestration") or {}
    summ_b = (orch.get("executive_ai_summary") or {})
    pred   = snapshot.get("predictive_insights") or []

    # ── Assemble briefing body from FactSheet ─────────────────── #
    priority_lines = [
        f"{i.get('ai_priority_level', '')}: {(i.get('message') or '')[:120]}".strip()
        for i in inc[:5]
        if i.get("message")
    ]

    exec_summary = (
        summ_b.get("headline")
        or (orch.get("unified_decision") or {}).get("statement")
        or (
            f"Executive briefing: TelCortex AI operational posture — "
            f"risk composite {ex['operational_risk_score']}/100, severity {ex['business_impact_severity']}, "
            f"trend {ex['trend']}."
        )
    )

    posture = (
        summ_b.get("operational_posture")
        or (
            f"Composite risk {ex['operational_risk_score']}/100 · "
            f"Open tickets {ex['open_tickets']} · "
            f"Severity {ex['business_impact_severity']} · "
            f"Trend {ex['trend']}."
        )
    )

    root = (
        f"ML domain breakdown — "
        f"Churn: {churn['probability_pct']}% ({churn['source']}) · "
        f"Fraud: {fraud['probability_pct']}% ({fraud['source']}) · "
        f"Congestion: {cong['probability_pct']}% ({cong['source']}) · "
        f"Revenue leakage: {rev['probability_pct']}% ({rev['source']}) · "
        f"Tower failure: {tower['probability_pct']}% ({tower['source']}). "
        f"Drop rate: {op['drop_rate']}% · Mean quality: {op['avg_quality_score']}."
    )

    biz = (
        bis.get("narrative")
        or summ_b.get("business_risk_outlook")
        or (
            f"Churn exposure {ex['churn_exposure_pct']}% · "
            f"Impacted subscribers {ex['impacted_subscribers']:,} · "
            f"SLA penalty ₹{ex['sla_penalty_exposure']:,.0f}."
        )
    )

    stab = (
        summ_b.get("stabilization_outlook")
        or (
            f"Forward model: {pred[0].get('message', '')[:200]}"
            if pred
            else "Stabilization tied to execution of recovery workstreams and SLA containment."
        )
    )

    actions_list: list[str] = []
    for a in (summ_b.get("executive_attention_areas") or []):
        actions_list.append(str(a))
    for act in acts[:5]:
        title = act.get("title")
        if title:
            tier = act.get("strategy_tier") or act.get("priority_tier") or ""
            actions_list.append(f"{title}" + (f" ({tier})" if tier else ""))
    seen: set[str] = set()
    actions_list = [x for x in actions_list if not (x in seen or seen.add(x))]  # type: ignore[func-returns-value]
    actions_list = actions_list[:6]

    # ── Attempt LLM for the narrative prose ──────────────────── #
    briefing_note = (pred[0].get("message") if pred else "") or "No acute horizon forecast."

    llm_briefing_msg = (
        "Generate a boardroom-ready executive briefing using ONLY the numbers from the fact sheet. "
        "Structure: operational posture summary, key risk drivers, business impact, stabilization plan."
    )
    llm_result = _try_llm(
        _build_system_prompt(_fact_sheet_text(ctx)),
        _build_user_prompt(llm_briefing_msg, INTENT_BRIEFING, snapshot),
    )
    llm_used = llm_result is not None

    if llm_result:
        exec_summary   = llm_result.get("executive_summary", exec_summary)
        root           = llm_result.get("root_cause_analysis", root)
        biz            = llm_result.get("business_impact", biz)
        stab           = llm_result.get("stabilization_outlook", stab)
        if llm_result.get("recommended_actions"):
            actions_list = llm_result["recommended_actions"][:6]

    # ── Assemble briefing document ────────────────────────────── #
    briefing_body = "\n\n".join([
        f"Operational posture\n{posture}",
        f"ML prediction summary\n"
        f"  Churn {churn['probability_pct']}% · Fraud {fraud['probability_pct']}% · "
        f"Congestion {cong['probability_pct']}% · "
        f"Revenue leakage {rev['probability_pct']}% · Tower failure {tower['probability_pct']}%",
        f"Business risk overview\n{biz}",
        f"Priority escalations\n" + (
            "\n".join(f"• {p}" for p in priority_lines) or "• None above P3 threshold."
        ),
        f"Stabilization forecast\n{stab}",
        f"Horizon intelligence\n{briefing_note}",
        f"Recommended leadership actions\n" + "\n".join(f"• {a}" for a in actions_list),
        f"AI confidence level: {round(conf * 100)}%  |  Source: TelCortex PredictionService + ValidationService",
    ])

    synth = {
        "executive_summary":             exec_summary,
        "root_cause_analysis":           root,
        "business_impact":               biz,
        "recommended_executive_actions": actions_list,
        "stabilization_outlook":         stab,
        "follow_up_suggestions":         _follow_ups_from_fs(fs, snapshot, INTENT_BRIEFING),
        "briefing_document":             briefing_body,
        "boardroom_header":              "TelCortex AI — Executive operational briefing",
    }
    wrapped = _wrap_copilot_response(
        synth, snapshot, ctx, INTENT_BRIEFING, llm_used=llm_used, briefing=True,
    )
    wrapped["ai_confidence_level"] = conf
    return wrapped


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 8 — Main copilot entrypoint                            #
# ═══════════════════════════════════════════════════════════════ #

def synthesize_copilot_response(
    snapshot: dict[str, Any],
    message: str,
    briefing: bool = False,
) -> dict[str, Any]:
    """
    Primary copilot synthesis function.

    Flow:
      1. Extract FactSheet from domain_predictions (prediction_service + validation_service).
      2. Classify intent.
      3. Build grounding system prompt (LLM cannot invent numbers).
      4. Attempt LLM — parse JSON response.
      5. Fall back to rule engine if LLM unavailable (also FactSheet-only).
      6. Return structured response with llm_used + evidence_sources.
    """
    if briefing or _classify_intent(message) == INTENT_BRIEFING:
        return build_executive_briefing(snapshot)

    intent = _classify_intent(message)
    ctx    = _build_grounding_context(snapshot)

    llm_result = _try_llm(
        _build_system_prompt(_fact_sheet_text(ctx)),
        _build_user_prompt(message, intent, snapshot),
    )
    llm_used = llm_result is not None

    if llm_result:
        synth = {
            "executive_summary":            (llm_result.get("executive_summary") or "").strip(),
            "root_cause_analysis":          (llm_result.get("root_cause_analysis") or "").strip(),
            "business_impact":              (llm_result.get("business_impact") or "").strip(),
            "stabilization_outlook":        (llm_result.get("stabilization_outlook") or "").strip(),
            "recommended_executive_actions": list(llm_result.get("recommended_actions") or [])[:5],
        }
    else:
        synth = _rule_based_response(ctx, snapshot, intent)

    wrapped = _wrap_copilot_response(synth, snapshot, ctx, intent, llm_used=llm_used)
    wrapped["briefing_document"] = None
    wrapped["boardroom_header"] = None
    return wrapped


# ═══════════════════════════════════════════════════════════════ #
#  SECTION 9 — Input helpers (unchanged API)                      #
# ═══════════════════════════════════════════════════════════════ #

def validate_copilot_message(message: str) -> tuple[bool, str]:
    if not message or not message.strip():
        return False, "Message required"
    if len(message) > 2000:
        return False, "Message too long (max 2000 characters)"
    return True, ""


def sanitize_message(message: str) -> str:
    return re.sub(r"\s+", " ", (message or "").strip())[:2000]
