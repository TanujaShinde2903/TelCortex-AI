import uuid
import logging
from collections import defaultdict

from app.extensions import db
from app.models.agent_result import AgentResult
from app.models.alert import Alert

logger = logging.getLogger(__name__)

CORRELATION_RULES = [
    {
        "id": "infrastructure_compromise",
        "title": "Infrastructure Compromise — Fraud + Network Anomaly on same record",
        "requires": {
            "fraud_detection": {"min_risk": 50},
            "network_anomaly": {"min_risk": 50},
        },
        "severity": "critical",
        "description": (
            "Simultaneous high-risk fraud and network anomaly detected on the same CDR. "
            "This pattern suggests the network infrastructure may be compromised, "
            "enabling fraudulent activity through degraded or exploited tower resources."
        ),
        "recommendation": "Isolate affected tower and escalate to security operations immediately.",
    },
    {
        "id": "coordinated_bypass",
        "title": "Coordinated Bypass Operation — Fraud + Revenue Leakage",
        "requires": {
            "fraud_detection": {"min_risk": 40, "raw_contains": ["bypass", "sim_box", "sim-box"]},
            "revenue_leakage": {"min_risk": 30},
        },
        "severity": "critical",
        "description": (
            "Fraud detection flagged bypass/SIM-box activity AND revenue leakage detected on the same record. "
            "This indicates a coordinated operation to route traffic through unauthorized channels "
            "while avoiding proper billing."
        ),
        "recommendation": "Block suspected SIM identifiers and audit billing pipeline for the affected routes.",
    },
    {
        "id": "degraded_service_chain",
        "title": "Degraded Service Chain — Network Issues Causing QoS Failure",
        "requires": {
            "network_anomaly": {"min_risk": 30},
            "qos_monitor": {"min_risk": 30, "raw_contains": ["grade: D", "grade: F", "D", "F", "poor", "critical"]},
        },
        "severity": "high",
        "description": (
            "Network anomalies are co-occurring with poor QoS grades on the same CDR. "
            "Root cause is likely infrastructure degradation rather than individual call issues."
        ),
        "recommendation": "Prioritize network restoration for the affected tower to recover service quality.",
    },
    {
        "id": "fraud_induced_revenue_loss",
        "title": "Fraud-Induced Revenue Loss — Fraud Linked to Billing Discrepancy",
        "requires": {
            "fraud_detection": {"min_risk": 50},
            "revenue_leakage": {"min_risk": 30},
        },
        "severity": "high",
        "description": (
            "High fraud risk co-occurs with revenue leakage on the same CDR. "
            "The billing discrepancy is likely a direct consequence of the fraudulent activity."
        ),
        "recommendation": "Quantify revenue impact and flag for fraud-recovery billing adjustment.",
    },
]


def _check_rule_match(rule, results_by_agent):
    """Check if a correlation rule matches a set of per-agent results for one CDR."""
    matched_agents = []

    for agent_type, conditions in rule["requires"].items():
        result = results_by_agent.get(agent_type)
        if not result:
            return None

        if result.risk_score < conditions.get("min_risk", 0):
            return None

        raw_keywords = conditions.get("raw_contains")
        if raw_keywords:
            raw = (result.raw_analysis or "").lower()
            findings_text = " ".join(result.findings or []).lower()
            combined = raw + " " + findings_text
            if not any(kw.lower() in combined for kw in raw_keywords):
                return None

        matched_agents.append(agent_type)

    return matched_agents


def correlate_batch(batch_id: str) -> dict:
    """Run cross-agent correlation on all completed results for a batch."""
    results = (
        AgentResult.query
        .filter_by(batch_id=batch_id, status="completed")
        .all()
    )

    if not results:
        return {"correlations_found": 0, "rules_triggered": {}}

    by_cdr = defaultdict(dict)
    for r in results:
        by_cdr[r.cdr_id][r.agent_type] = r

    correlations_found = 0
    rules_triggered = defaultdict(int)
    new_alerts = []

    for cdr_id, agents in by_cdr.items():
        for rule in CORRELATION_RULES:
            matched = _check_rule_match(rule, agents)
            if not matched:
                continue

            corr_id = f"corr-{rule['id']}-{uuid.uuid4().hex[:8]}"

            risk_scores = [agents[a].risk_score for a in matched if agents[a].risk_score]
            boosted_risk = min(100, max(risk_scores) * 1.2) if risk_scores else 75

            desc_parts = [
                rule["description"],
                "",
                "Correlated agents:",
            ]
            for a in matched:
                r = agents[a]
                finding = r.findings[0] if r.findings else "no details"
                desc_parts.append(f"  • {a}: risk {r.risk_score} — {finding}")
            desc_parts.append(f"\nRecommendation: {rule['recommendation']}")

            alert = Alert(
                agent_type="correlation_engine",
                severity=rule["severity"],
                title=rule["title"][:200],
                description="\n".join(desc_parts),
                cdr_id=cdr_id,
                metadata_json={
                    "correlation_rule": rule["id"],
                    "correlated_agents": matched,
                    "boosted_risk": round(boosted_risk, 1),
                    "original_risks": {a: agents[a].risk_score for a in matched},
                },
                batch_id=batch_id,
                correlation_id=corr_id,
            )
            new_alerts.append(alert)

            correlations_found += 1
            rules_triggered[rule["id"]] += 1

    if new_alerts:
        db.session.add_all(new_alerts)
        db.session.commit()

    logger.info(
        "Correlation engine: batch %s — %d correlations found, rules: %s",
        batch_id, correlations_found, dict(rules_triggered),
    )

    return {
        "correlations_found": correlations_found,
        "rules_triggered": dict(rules_triggered),
        "alerts_created": len(new_alerts),
    }
