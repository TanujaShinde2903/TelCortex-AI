import json
import logging
from datetime import datetime
from flask import Blueprint, request, current_app
from app.extensions import db
from app.models.alert import Alert
from app.services.remediation_service import (
    available_actions_for_alert,
    execute_action,
    history_for_alert,
)
from app.utils.helpers import api_response, paginate_query
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.route("/", methods=["GET"])
def list_alerts():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    severity = request.args.get("severity")
    agent_type = request.args.get("agent_type")
    resolved = request.args.get("resolved")
    auto_resolved = request.args.get("auto_resolved")

    oid = get_operator_id()
    query = Alert.query.order_by(Alert.created_at.desc())

    if oid:
        query = query.filter_by(operator_id=oid)
    if severity:
        query = query.filter_by(severity=severity)
    if agent_type:
        query = query.filter_by(agent_type=agent_type)
    if resolved is not None:
        query = query.filter_by(is_resolved=resolved.lower() in ("true", "1"))
    if auto_resolved is not None:
        query = query.filter_by(auto_resolved=auto_resolved.lower() in ("true", "1"))

    result = paginate_query(query, page, per_page)
    return api_response(data=result)


@alerts_bp.route("/auto-resolved-count", methods=["GET"])
def auto_resolved_count():
    """Return count of auto-resolved alerts in the last N hours (default 24)."""
    from sqlalchemy import and_
    hours = request.args.get("hours", 24, type=int)
    cutoff = datetime.utcnow() - __import__("datetime").timedelta(hours=hours)
    oid = get_operator_id()
    q = Alert.query.filter(
        and_(
            Alert.auto_resolved == True,  # noqa: E712
            Alert.resolved_at >= cutoff,
        )
    )
    if oid:
        q = q.filter(Alert.operator_id == oid)
    count = q.count()
    return api_response(data={"auto_resolved_count": count, "hours": hours})


@alerts_bp.route("/summary", methods=["GET"])
def alert_summary():
    from sqlalchemy import func

    oid = get_operator_id()
    sev_q = db.session.query(Alert.severity, func.count(Alert.id)).filter(Alert.is_resolved == False)  # noqa: E712
    agt_q = db.session.query(Alert.agent_type, func.count(Alert.id)).filter(Alert.is_resolved == False)  # noqa: E712
    active_q = Alert.query.filter_by(is_resolved=False)
    resolved_q = Alert.query.filter_by(is_resolved=True)
    recent_q = Alert.query.filter_by(is_resolved=False)
    if oid:
        sev_q = sev_q.filter(Alert.operator_id == oid)
        agt_q = agt_q.filter(Alert.operator_id == oid)
        active_q = active_q.filter_by(operator_id=oid)
        resolved_q = resolved_q.filter_by(operator_id=oid)
        recent_q = recent_q.filter_by(operator_id=oid)

    by_severity = dict(sev_q.group_by(Alert.severity).all())
    by_agent = dict(agt_q.group_by(Alert.agent_type).all())
    total_active = active_q.count()
    total_resolved = resolved_q.count()

    recent = (
        recent_q
        .order_by(Alert.created_at.desc())
        .limit(10)
        .all()
    )

    return api_response(data={
        "by_severity": by_severity,
        "by_agent": by_agent,
        "total_active": total_active,
        "total_resolved": total_resolved,
        "recent": [a.to_dict() for a in recent],
    })


@alerts_bp.route("/<int:alert_id>/resolve", methods=["POST"])
def resolve_alert(alert_id):
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return api_response(message="Alert not found", status=404)

    alert.is_resolved = True
    alert.resolved_at = datetime.utcnow()
    db.session.commit()

    return api_response(data=alert.to_dict(), message="Alert resolved")


@alerts_bp.route("/<int:alert_id>/feedback", methods=["POST"])
def submit_feedback(alert_id):
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return api_response(message="Alert not found", status=404)

    body = request.get_json(silent=True) or {}
    feedback = body.get("feedback")
    if feedback not in ("true_positive", "false_positive"):
        return api_response(message="feedback must be 'true_positive' or 'false_positive'", status=400)

    alert.feedback = feedback
    alert.feedback_by = body.get("username", "operator")
    alert.feedback_at = datetime.utcnow()
    alert.feedback_notes = body.get("notes", "")
    db.session.commit()

    return api_response(data=alert.to_dict(), message=f"Alert marked as {feedback.replace('_', ' ')}")


@alerts_bp.route("/<int:alert_id>/actions", methods=["GET"])
def list_alert_actions(alert_id):
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return api_response(message="Alert not found", status=404)

    return api_response(data={
        "available": available_actions_for_alert(alert),
        "history": history_for_alert(alert),
        "alert_resolved": alert.is_resolved,
    })


@alerts_bp.route("/<int:alert_id>/explain", methods=["GET"])
def explain_alert(alert_id):
    """Generate an LLM-grounded natural-language explanation for an alert."""
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return api_response(message="Alert not found", status=404)

    # Build a rich context for the LLM
    meta = alert.metadata_json or {}
    cdr_summary = {}
    if alert.cdr_id:
        from app.models.cdr import CDRRecord
        cdr = db.session.get(CDRRecord, alert.cdr_id)
        if cdr:
            cdr_summary = {
                "caller": cdr.caller_number,
                "callee": cdr.callee_number,
                "call_type": cdr.call_type,
                "duration_seconds": cdr.duration_seconds,
                "tower": cdr.cell_tower_id,
                "signal_dBm": cdr.signal_strength,
                "quality_score": cdr.call_quality_score,
                "billing_amount": cdr.billing_amount,
                "is_international": cdr.is_international,
                "status": cdr.status,
            }

    agent_labels = {
        "fraud_detection": "Fraud Detection",
        "network_anomaly": "Network Anomaly",
        "revenue_leakage": "Revenue Leakage",
        "qos_monitor": "QoS Monitor",
        "churn_prediction": "Churn Prediction",
        "correlation_engine": "Correlation Engine",
        "timeseries_analyzer": "Time-Series Analyzer",
    }

    prompt = (
        f"Explain this telecom alert in plain English for a network operations manager. "
        f"Be concise (3-5 sentences). Focus on what happened, why it matters in rupee terms, "
        f"and what should be done. Do NOT use markdown headers.\n\n"
        f"Alert: {alert.title}\n"
        f"Agent: {agent_labels.get(alert.agent_type, alert.agent_type)}\n"
        f"Severity: {alert.severity}\n"
        f"Estimated Loss: ₹{meta.get('estimated_loss', 'unknown')}\n"
        f"Impacted Subscribers: {meta.get('impacted_subscribers', 'unknown')}\n"
        f"Metadata: {json.dumps({k: v for k, v in meta.items() if k not in ('impacted_subscribers', 'estimated_loss')}, default=str)}\n"
        f"Description: {alert.description or 'N/A'}\n"
        f"CDR Context: {json.dumps(cdr_summary, default=str) if cdr_summary else 'N/A'}"
    )

    groq_key = current_app.config.get("GROQ_API_KEY", "")
    if groq_key:
        try:
            import httpx
            system_msg = (
                "You are TelCortex AI, an expert telecom network analyst. "
                "Respond with a JSON object containing a single key \"explanation\" whose value is "
                "a plain-English explanation string (no markdown, 3-5 sentences)."
            )
            client = httpx.Client(timeout=20.0)
            try:
                response = client.post(
                    current_app.config["GROQ_API_URL"],
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": current_app.config["GROQ_MODEL"],
                        "messages": [
                            {"role": "system", "content": system_msg},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.3,
                        "max_tokens": 300,
                        "response_format": {"type": "json_object"},
                    },
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                explanation = parsed.get("explanation", content)
            finally:
                client.close()

            return api_response(data={
                "explanation": explanation,
                "engine": "llm",
                "generated_at": datetime.utcnow().isoformat() + "Z",
            })
        except Exception as exc:
            logger.warning("LLM explain failed, using rule-based fallback: %s", exc)

    # Rule-based fallback
    severity_text = {
        "critical": "This is a critical incident requiring immediate escalation.",
        "high": "This high-severity issue warrants prompt investigation.",
        "medium": "This medium-severity finding should be reviewed soon.",
        "low": "This low-severity observation is for informational monitoring.",
    }.get(alert.severity or "medium", "This alert requires review.")

    agent_text = {
        "fraud_detection": f"The fraud detection agent flagged suspicious call activity on CDR #{alert.cdr_id}.",
        "network_anomaly": f"The network anomaly agent detected degraded signal or quality metrics.",
        "revenue_leakage": f"The revenue leakage agent identified a billing discrepancy.",
        "qos_monitor": f"The QoS monitor detected call quality falling below SLA targets.",
        "churn_prediction": f"The churn prediction agent identified a subscriber at high risk of leaving.",
        "correlation_engine": f"The correlation engine found this alert is linked to multiple simultaneous issues.",
        "timeseries_analyzer": f"The time-series analyzer detected an unusual trend or spike.",
    }.get(alert.agent_type, f"Agent {alert.agent_type} raised this alert.")

    loss_text = ""
    if meta.get("estimated_loss"):
        loss_text = f" Estimated financial exposure: ₹{meta['estimated_loss']}."

    fallback_explanation = (
        f"{agent_text} {severity_text}{loss_text} "
        f"Review the linked CDR and metadata for details, then apply the recommended remediation action."
    )

    return api_response(data={
        "explanation": fallback_explanation,
        "engine": "rule_based",
        "generated_at": datetime.utcnow().isoformat() + "Z",
    })


@alerts_bp.route("/<int:alert_id>/take-action", methods=["POST"])
def take_alert_action(alert_id):
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return api_response(message="Alert not found", status=404)

    body = request.get_json(silent=True) or {}
    action_type = body.get("action_type")
    if not action_type:
        return api_response(message="action_type is required", status=400)

    username = body.get("username", "operator")
    params = body.get("params") or {}

    action, err = execute_action(alert, action_type, params=params, username=username)
    if err:
        return api_response(message=err, status=400)

    summary = (action.details or {}).get("summary") if action else None
    return api_response(
        data={"action": action.to_dict() if action else None, "alert_resolved": alert.is_resolved},
        message=summary or f"Action {action_type} executed",
    )
