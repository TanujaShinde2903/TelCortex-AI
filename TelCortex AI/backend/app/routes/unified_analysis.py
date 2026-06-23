"""
Unified Analysis Route
======================
POST /api/unified-analysis
"""

import logging
from flask import Blueprint, request, current_app
from app.utils.helpers import api_response
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

unified_analysis_bp = Blueprint("unified_analysis", __name__)


def _get_latest_batch_id(operator_id: str):
    from app.extensions import db
    from app.models.agent_result import AgentResult
    q = db.session.query(AgentResult.batch_id).filter(AgentResult.status == "completed")
    if operator_id:
        q = q.filter(AgentResult.operator_id == operator_id)
    row = q.order_by(AgentResult.created_at.desc()).first()
    return row[0] if row else None


@unified_analysis_bp.route("", methods=["POST"])
def unified_analysis():
    """
    Run a complete Unified Telecom Incident Analysis.

    Request body (JSON, all optional):
        batch_id       : Analyse a specific batch. Defaults to latest.
        trigger_demo   : boolean -- force demo mode.
        operator_id    : Override tenant.

    Returns:
        { analytics_summary, executive_decision, business_outcomes }
    """
    body = request.get_json(silent=True) or {}
    oid = body.get("operator_id") or get_operator_id()
    trigger_demo = bool(body.get("trigger_demo", False))

    batch_id = body.get("batch_id") or ""
    if not batch_id:
        batch_id = _get_latest_batch_id(oid) or ""

    if not batch_id and not trigger_demo:
        return api_response(
            message="No batch_id provided and no processed batches found. "
                    "Upload CDRs first or pass trigger_demo=true.",
            status=400,
        )

    # Step 1: Aggregate findings
    try:
        from app.services.findings_aggregator import aggregate_batch_findings, _empty_summary
        if batch_id:
            analytics_summary = aggregate_batch_findings(batch_id, operator_id=oid)
        else:
            analytics_summary = _empty_summary("demo")
    except Exception as exc:
        logger.exception("Findings aggregation failed for batch %s", batch_id)
        return api_response(message=f"Analytics aggregation error: {exc}", status=500)

    # Step 2: AI Decision Engine (1 LLM call, or demo/cached)
    try:
        from app.services.ai_decision_engine import AIDecisionEngine
        engine = AIDecisionEngine.from_app_config(dict(current_app.config))
        executive_decision = engine.analyze(analytics_summary, force_demo=trigger_demo)
    except Exception as exc:
        logger.exception("AI Decision Engine failed for batch %s", batch_id)
        executive_decision = {
            "executive_summary": "AI analysis unavailable -- see analytics summary.",
            "error": str(exc),
            "ai_confidence_score": 0.0,
            "priority": "medium",
        }

    # Step 3: Business outcomes
    business_outcomes = _compute_business_outcomes(batch_id, oid)

    return api_response(data={
        "analytics_summary": analytics_summary,
        "executive_decision": executive_decision,
        "business_outcomes": business_outcomes,
    })


def _compute_business_outcomes(batch_id: str, operator_id: str) -> dict:
    """Count tickets/actions created for alerts in this batch."""
    if not batch_id:
        return {"tickets_created": 0, "actions_triggered": 0, "revenue_protected": 0.0}
    try:
        from app.extensions import db
        from app.models.ticket import Ticket
        from app.models.action import Action
        from app.models.alert import Alert

        # All alert IDs for this batch (fast indexed lookup)
        alert_ids_q = (
            db.session.query(Alert.id)
            .filter(Alert.batch_id == batch_id)
        )
        if operator_id:
            alert_ids_q = alert_ids_q.filter(Alert.operator_id == operator_id)
        alert_ids = [row[0] for row in alert_ids_q.all()]

        if not alert_ids:
            return {"tickets_created": 0, "actions_triggered": 0, "revenue_protected": 0.0}

        tickets_created = Ticket.query.filter(Ticket.alert_id.in_(alert_ids)).count()
        actions_triggered = Action.query.filter(Action.alert_id.in_(alert_ids)).count()

        # Revenue protected: estimated_loss on auto-resolved fraud alerts
        revenue_protected = 0.0
        fraud_resolved = (
            Alert.query
            .filter(Alert.id.in_(alert_ids))
            .filter_by(agent_type="fraud_detection", auto_resolved=True)
            .all()
        )
        for a in fraud_resolved:
            meta = a.metadata_json or {}
            revenue_protected += float(meta.get("estimated_loss") or 0)

        return {
            "tickets_created": tickets_created,
            "actions_triggered": actions_triggered,
            "revenue_protected": round(revenue_protected, 2),
        }
    except Exception:
        logger.exception("Failed to compute business outcomes for batch %s", batch_id)
        return {"tickets_created": 0, "actions_triggered": 0, "revenue_protected": 0.0}