"""
Findings Aggregator
===================
Aggregates AgentResult records for a completed batch into a structured
summary that can be fed directly into the AI Decision Engine.

No LLM calls are made here -- pure DB aggregation over rule-based findings.
"""

import json
import logging
from collections import defaultdict
from typing import Optional

logger = logging.getLogger(__name__)

_CRITICAL = 75
_HIGH = 50
_MEDIUM = 25


def aggregate_batch_findings(
    batch_id: str,
    operator_id: Optional[str] = None,
    top_findings_limit: int = 10,
) -> dict:
    """
    Query all completed AgentResult rows for batch_id and return a
    structured summary suitable for the AI Decision Engine.
    """
    from app.extensions import db
    from app.models.agent_result import AgentResult

    query = db.session.query(AgentResult).filter(
        AgentResult.batch_id == batch_id,
        AgentResult.status == "completed",
    )
    if operator_id:
        query = query.filter(AgentResult.operator_id == operator_id)

    results = query.all()

    if not results:
        logger.warning("No completed agent results found for batch %s", batch_id)
        return _empty_summary(batch_id)

    total_cdrs_set: set = set()
    high_risk_cdr_set: set = set()
    affected_subscriber_set: set = set()

    revenue_leakage_events = 0
    network_incidents = 0
    qos_violations = 0
    fraud_cases = 0
    cx_incidents = 0
    churn_risk_high_count = 0

    estimated_revenue_at_risk = 0.0

    severity_breakdown = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    agent_summaries: dict = defaultdict(lambda: {
        "total": 0, "high_risk": 0, "critical": 0, "avg_risk": 0.0,
        "total_risk": 0.0, "top_findings": [],
    })

    critical_findings_pool = []
    all_recommendations = []

    for r in results:
        total_cdrs_set.add(r.cdr_id)
        risk = float(r.risk_score or 0)
        agent = r.agent_type or "unknown"

        if risk >= _CRITICAL:
            severity_breakdown["critical"] += 1
        elif risk >= _HIGH:
            severity_breakdown["high"] += 1
        elif risk >= _MEDIUM:
            severity_breakdown["medium"] += 1
        else:
            severity_breakdown["low"] += 1

        ag = agent_summaries[agent]
        ag["total"] += 1
        ag["total_risk"] += risk
        if risk >= _HIGH:
            ag["high_risk"] += 1
            high_risk_cdr_set.add(r.cdr_id)
        if risk >= _CRITICAL:
            ag["critical"] += 1

        if agent == "revenue_leakage" and risk >= _MEDIUM:
            revenue_leakage_events += 1
        elif agent == "network_anomaly" and risk >= _MEDIUM:
            network_incidents += 1
        elif agent == "qos_monitor" and risk >= _MEDIUM:
            qos_violations += 1
        elif agent == "fraud_detection" and risk >= _MEDIUM:
            fraud_cases += 1
        elif agent == "customer_experience" and risk >= _MEDIUM:
            cx_incidents += 1

        if agent == "fraud_detection" and risk >= _MEDIUM:
            try:
                raw = r.raw_analysis or ""
                raw_dict = json.loads(raw) if raw.startswith("{") else {}
                estimated_revenue_at_risk += float(raw_dict.get("estimated_loss", 0) or 0)
            except Exception:
                pass

        if agent == "customer_experience":
            try:
                raw = r.raw_analysis or ""
                raw_dict = json.loads(raw) if raw.startswith("{") else {}
                if raw_dict.get("churn_risk") == "high":
                    churn_risk_high_count += 1
                    affected_subscriber_set.add(r.cdr_id)
            except Exception:
                pass

        findings = r.findings or []
        if isinstance(findings, str):
            try:
                findings = json.loads(findings)
            except Exception:
                findings = [findings]

        for f in (findings or []):
            if risk >= _HIGH:
                critical_findings_pool.append({
                    "risk_score": risk,
                    "agent": agent,
                    "finding": f,
                })
                if risk >= _CRITICAL:
                    ag["top_findings"].append(f)

        recs = r.recommendations or []
        if isinstance(recs, str):
            try:
                recs = json.loads(recs)
            except Exception:
                recs = [recs]
        all_recommendations.extend(recs or [])

    for agent, ag in agent_summaries.items():
        ag["avg_risk"] = round(ag["total_risk"] / ag["total"], 1) if ag["total"] else 0.0
        ag.pop("total_risk", None)
        ag["top_findings"] = ag["top_findings"][:3]

    critical_findings_pool.sort(key=lambda x: x["risk_score"], reverse=True)
    seen_findings: set = set()
    critical_findings = []
    for item in critical_findings_pool:
        key = item["finding"][:80]
        if key not in seen_findings:
            seen_findings.add(key)
            critical_findings.append(item)
        if len(critical_findings) >= top_findings_limit:
            break

    rec_counts: dict = defaultdict(int)
    for rec in all_recommendations:
        rec_counts[rec[:100]] += 1
    top_recommended_actions = [
        r for r, _ in sorted(rec_counts.items(), key=lambda x: x[1], reverse=True)
    ][:8]

    total_cdrs = len(total_cdrs_set)
    high_risk_subscribers = len(high_risk_cdr_set)
    affected_customers = max(len(affected_subscriber_set), cx_incidents)

    logger.info(
        "Batch %s aggregated: %d CDRs, %d high-risk, %d fraud, %d leakage, "
        "%d network, %d QoS, %.2f revenue at risk",
        batch_id, total_cdrs, high_risk_subscribers, fraud_cases,
        revenue_leakage_events, network_incidents, qos_violations,
        estimated_revenue_at_risk,
    )

    return {
        "batch_id": batch_id,
        "total_cdrs_processed": total_cdrs,
        "high_risk_subscribers": high_risk_subscribers,
        "revenue_leakage_events": revenue_leakage_events,
        "network_incidents": network_incidents,
        "qos_violations": qos_violations,
        "fraud_cases": fraud_cases,
        "cx_incidents": cx_incidents,
        "churn_risk_high_count": churn_risk_high_count,
        "affected_customers": affected_customers,
        "estimated_revenue_at_risk": round(estimated_revenue_at_risk, 2),
        "severity_breakdown": severity_breakdown,
        "agent_summaries": dict(agent_summaries),
        "critical_findings": critical_findings,
        "top_recommended_actions": top_recommended_actions,
    }


def _empty_summary(batch_id: str) -> dict:
    return {
        "batch_id": batch_id,
        "total_cdrs_processed": 0,
        "high_risk_subscribers": 0,
        "revenue_leakage_events": 0,
        "network_incidents": 0,
        "qos_violations": 0,
        "fraud_cases": 0,
        "cx_incidents": 0,
        "churn_risk_high_count": 0,
        "affected_customers": 0,
        "estimated_revenue_at_risk": 0.0,
        "severity_breakdown": {"critical": 0, "high": 0, "medium": 0, "low": 0},
        "agent_summaries": {},
        "critical_findings": [],
        "top_recommended_actions": [],
    }