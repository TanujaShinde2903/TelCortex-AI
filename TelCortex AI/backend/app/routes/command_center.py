import logging

from flask import Blueprint, request

from app.extensions import db
from app.models.alert import Alert
from app.services.action_engine import evaluate_actions
from app.services.command_center_service import build_command_center_snapshot
from app.services.forecast_audit_service import get_forecast_audit_service
from app.services.executive_copilot_service import (
    sanitize_message,
    synthesize_copilot_response,
    validate_copilot_message,
)
from app.services.remediation_service import execute_action
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

command_center_bp = Blueprint("command_center", __name__)

# Maps action_type → which agent_type's alerts to search when no alert_id is given
_ACTION_DOMAIN = {
    "block_sim":            "fraud_detection",
    "block_number":         "fraud_detection",
    "reroute_traffic":      "network_anomaly",
    "schedule_maintenance": "network_anomaly",
    "hold_billing":         "revenue_leakage",
    "offer_retention":      "churn_prediction",
    "escalate_priority":    "qos_monitor",
}


_REC_ID_MAP = {
    "reroute-traffic":           "reroute_traffic",
    "temp-bw-expansion":         "reroute_traffic",
    "neighbor-load-balance":     "reroute_traffic",
    "fraud-isolation":           "block_sim",
    "field-dispatch":            "schedule_maintenance",
    "retention-outreach":        "offer_retention",
    "charging-reconcile":        "hold_billing",
    "prb-optimize":              "escalate_priority",
    "scheduler-peak-window":     "escalate_priority",
    "ai-followup-ran":           "escalate_priority",
    "infra-densification-study": "escalate_priority",
    "preventive-patrol":         "escalate_priority",
    "ai-followup-churn":         "offer_retention",
    "ai-followup-revenue":       "hold_billing",
}


@command_center_bp.route("/execute-recommended", methods=["POST"])
def execute_recommended():
    """Execute a recommended action, optionally targeting a specific alert."""
    body = request.get_json(silent=True) or {}
    action_type = body.get("action_type")
    alert_id = body.get("alert_id")

    # Translate hyphenated recommendation IDs to action engine underscore types
    action_type = _REC_ID_MAP.get(action_type, action_type)

    if not action_type or action_type not in _ACTION_DOMAIN:
        return api_response(message="Invalid or missing action_type", status=400)

    if alert_id:
        alert = db.session.get(Alert, alert_id)
    else:
        domain = _ACTION_DOMAIN[action_type]
        alert = (
            Alert.query
            .filter_by(is_resolved=False, agent_type=domain)
            .order_by(Alert.created_at.desc())
            .first()
        )

    if not alert:
        return api_response(message="No eligible alert found for this action", status=404)

    action, err = execute_action(alert, action_type, params={}, username="command_center")
    if err:
        return api_response(message=err, status=400)

    return api_response(
        data={
            "action": action.to_dict(),
            "alert_resolved": alert.is_resolved,
            "alert_id": alert.id,
        },
        message=f"Executed: {action_type}",
    )


@command_center_bp.route("/run-on-active-alerts", methods=["POST"])
def run_on_active_alerts():
    """Run the action engine on all current critical/high alerts."""
    alerts = (
        Alert.query
        .filter_by(is_resolved=False)
        .filter(Alert.severity.in_(["critical", "high"]))
        .order_by(Alert.created_at.desc())
        .limit(20)
        .all()
    )

    processed = actions_created = auto_executed = 0
    for alert in alerts:
        created = evaluate_actions(alert)
        actions_created += len(created)
        auto_executed += sum(1 for a in created if a.auto_approved)
        processed += 1

    return api_response(
        data={
            "processed": processed,
            "actions_created": actions_created,
            "auto_executed": auto_executed,
        },
        message=f"Ran agents on {processed} active alerts",
    )


@command_center_bp.route("/validation-status", methods=["GET"])
def validation_status():
    """Per-section validation dashboard — sourced from ValidationService."""
    try:
        operator_id = request.args.get("operator_id", "default")
        snapshot = build_command_center_snapshot(operator_id)
        data = snapshot.get("validation_status")
        if not data:
            from app.services.validation_service import get_validation_service
            data = get_validation_service().build_command_center_validation_status(
                domain_predictions=snapshot.get("domain_predictions") or {},
                predictive_insights=snapshot.get("predictive_insights") or [],
                multi_agent_orchestration=snapshot.get("multi_agent_orchestration") or {},
                business_impact_simulation=snapshot.get("business_impact_simulation") or {},
                executive_risk=snapshot.get("executive_risk") or {},
                generated_at=snapshot.get("generated_at"),
            )
        return api_response(data=data)
    except Exception as e:
        logger.exception("validation status failed")
        return api_response(message="Validation status failed", status=500, error=str(e))


@command_center_bp.route("/snapshot", methods=["GET"])
def snapshot():
    """Unified AI Command Center payload: incidents, executive risk, actions, predictions."""
    try:
        data = build_command_center_snapshot()
        return api_response(data=data)
    except Exception as e:
        logger.exception("command_center snapshot failed")
        return api_response(message="Command Center aggregation failed", status=500, error=str(e))


@command_center_bp.route("/forecast-audit", methods=["GET"])
def forecast_audit_list():
    """Audit trail for all predictive insights in the current Command Center snapshot."""
    try:
        operator_id = request.args.get("operator_id", "default")
        snapshot = build_command_center_snapshot(operator_id)
        svc = get_forecast_audit_service()
        trail = svc.build_audit_trail(operator_id, snapshot)
        return api_response(data={
            "generated_at": snapshot.get("generated_at"),
            "count": len(trail),
            "forecasts": trail,
        })
    except Exception as e:
        logger.exception("forecast audit list failed")
        return api_response(message="Forecast audit failed", status=500, error=str(e))


@command_center_bp.route("/forecast-audit/<forecast_id>", methods=["GET"])
def forecast_audit_detail(forecast_id: str):
    """Single forecast audit record by insight id."""
    try:
        operator_id = request.args.get("operator_id", "default")
        snapshot = build_command_center_snapshot(operator_id)
        svc = get_forecast_audit_service()
        record = svc.get_forecast_audit(forecast_id, operator_id, snapshot)
        if not record:
            return api_response(message=f"Forecast not found: {forecast_id}", status=404)
        return api_response(data=record)
    except Exception as e:
        logger.exception("forecast audit detail failed for %s", forecast_id)
        return api_response(message="Forecast audit failed", status=500, error=str(e))


@command_center_bp.route("/copilot", methods=["POST"])
def copilot():
    """Executive AI Copilot — NL answers synthesized from live Command Center state."""
    if not request.is_json:
        return api_response(message="JSON body required", status=400)

    body = request.json or {}
    briefing = bool(body.get("briefing") or body.get("executive_briefing"))
    message = sanitize_message(body.get("message", ""))

    if briefing and not message:
        message = "Generate executive briefing"

    if not briefing:
        ok, err = validate_copilot_message(message)
        if not ok:
            return api_response(message=err, status=400)

    try:
        snapshot = build_command_center_snapshot()
        data = synthesize_copilot_response(snapshot, message, briefing=briefing)
        return api_response(data=data)
    except Exception as e:
        logger.exception("executive copilot failed")
        return api_response(message="Copilot synthesis failed", status=500, error=str(e))
