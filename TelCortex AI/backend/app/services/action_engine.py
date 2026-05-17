import logging
from datetime import datetime

from app.extensions import db, socketio
from app.models.action import Action
from app.models.alert import Alert
logger = logging.getLogger(__name__)

ACTION_RULES = [
    # ── Fraud Detection ───────────────────────────────────────────────────
    {
        "agent_type": "fraud_detection",
        "min_risk": 75,
        "metadata_match": {"fraud_type": ["sim_box", "sim-box"]},
        "action_type": "block_sim",
        "auto_approve_if_confidence": 0.85,  # was 0.9 — expanded for faster auto-execution
        "details_template": "Block SIM card associated with suspected SIM-box fraud on CDR #{cdr_id}",
    },
    {
        "agent_type": "fraud_detection",
        "min_risk": 70,
        "metadata_match": {"fraud_type": ["premium_rate_abuse", "premium_rate"]},
        "action_type": "block_number",
        "auto_approve_if_confidence": 0.85,  # was 0.0 — now auto-executes on high confidence
        "details_template": "Block premium-rate number involved in billing abuse on CDR #{cdr_id}",
    },
    {
        "agent_type": "fraud_detection",
        "min_risk": 65,
        "metadata_match": {"fraud_type": ["bypass_fraud", "behavioral_deviation"]},
        "action_type": "block_sim",
        "auto_approve_if_confidence": 0.85,
        "details_template": "Block SIM flagged for bypass/behavioral fraud on CDR #{cdr_id}",
    },
    # ── Network Anomaly ────────────────────────────────────────────────────
    {
        "agent_type": "network_anomaly",
        "min_risk": 60,
        "metadata_match": {},
        "action_type": "reroute_traffic",
        "auto_approve_if_confidence": 0.80,  # was None — now auto-executes on confidence ≥0.80
        "details_template": "Reroute traffic away from degraded tower flagged on CDR #{cdr_id}",
    },
    {
        "agent_type": "network_anomaly",
        "min_risk": 40,
        "metadata_match": {"anomaly_type": ["signal_degradation", "persistent_degradation"]},
        "action_type": "schedule_maintenance",
        "auto_approve_if_confidence": 0.80,  # was 0.0 — now auto-executes on confidence ≥0.80
        "details_template": "Schedule maintenance for tower with persistent signal degradation (CDR #{cdr_id})",
    },
    # ── Revenue Leakage ────────────────────────────────────────────────────
    {
        "agent_type": "revenue_leakage",
        "min_risk": 65,
        "metadata_match": {},
        "action_type": "hold_billing",
        "auto_approve_if_confidence": 0.85,  # was None — now auto-executes on confidence ≥0.85
        "details_template": "Place billing hold pending review of leakage on CDR #{cdr_id}",
    },
    # ── QoS Monitor ────────────────────────────────────────────────────────
    {
        "agent_type": "qos_monitor",
        "min_risk": 55,
        "metadata_match": {},
        "action_type": "schedule_maintenance",
        "auto_approve_if_confidence": 0.80,  # new rule — QoS degradation triggers maintenance
        "details_template": "Schedule maintenance for tower with QoS degradation on CDR #{cdr_id}",
    },
    # ── Churn Prediction ───────────────────────────────────────────────────
    {
        "agent_type": "churn_prediction",
        "min_risk": 60,
        "metadata_match": {},
        "action_type": "offer_retention",
        "auto_approve_if_confidence": 0.75,  # was 0.0 — now auto-executes on confidence ≥0.75
        "details_template": "Trigger retention offer for at-risk subscriber on CDR #{cdr_id}",
    },
    # ── Time-series Analyzer (fleet-level signals) ─────────────────────────
    {
        "agent_type": "timeseries_analyzer",
        "min_risk": 0,
        "metadata_match": {"trend_type": ["signal_degradation", "persistent_degradation"]},
        "action_type": "schedule_maintenance",
        "auto_approve_if_confidence": 0.75,  # was None — fleet-level degradation auto-schedules
        "details_template": "Schedule maintenance for tower with degrading signal (alert #{cdr_id})",
    },
    {
        "agent_type": "timeseries_analyzer",
        "min_risk": 0,
        "metadata_match": {"trend_type": ["zscore_anomaly"]},
        "action_type": "reroute_traffic",
        "auto_approve_if_confidence": 0.75,  # was None — z-score anomaly auto-reroutes
        "details_template": "Reroute traffic — z-score anomaly detected on tower (alert #{cdr_id})",
    },
    {
        "agent_type": "timeseries_analyzer",
        "min_risk": 0,
        "metadata_match": {"trend_type": ["fraud_spike"]},
        "action_type": "escalate_priority",
        "auto_approve_if_confidence": 0.70,  # was None — fraud spikes auto-escalate
        "details_template": "Escalate priority — fraud spike detected (alert #{cdr_id})",
    },
    {
        "agent_type": "timeseries_analyzer",
        "min_risk": 0,
        "metadata_match": {"trend_type": ["revenue_spike"]},
        "action_type": "hold_billing",
        "auto_approve_if_confidence": 0.75,  # was None — revenue spikes auto-hold billing
        "details_template": "Hold billing — revenue leakage spike detected (alert #{cdr_id})",
    },
]

ACTION_LABELS = {
    "block_sim": "Block SIM",
    "block_number": "Block Number",
    "reroute_traffic": "Reroute Traffic",
    "hold_billing": "Hold Billing",
    "escalate_priority": "Escalate Priority",
    "schedule_maintenance": "Schedule Maintenance",
    "offer_retention": "Offer Retention",
}

TEAM_MAP = {
    "block_sim": "fraud_team",
    "block_number": "fraud_team",
    "reroute_traffic": "network_ops",
    "hold_billing": "revenue_assurance",
    "escalate_priority": "network_ops",
    "schedule_maintenance": "network_ops",
    "offer_retention": "customer_care",
}


def _metadata_matches(alert_meta, rule_match):
    """Check if alert metadata satisfies rule match conditions."""
    if not rule_match:
        return True
    for key, allowed_values in rule_match.items():
        val = (alert_meta or {}).get(key, "")
        if isinstance(val, str):
            val = val.lower()
        if not any(v.lower() in str(val).lower() for v in allowed_values):
            return False
    return True


def evaluate_actions(alert, agent_result=None):
    """Evaluate action rules against an alert and optionally its agent result. Returns list of created Actions."""
    created = []
    risk = 0
    confidence = 0.0

    if agent_result:
        risk = agent_result.risk_score or 0
        confidence = agent_result.confidence or 0.0
    else:
        meta = alert.metadata_json or {}
        risk = meta.get("boosted_risk", 0) or meta.get("risk_score", 0) or 0
        if alert.severity == "critical":
            risk = max(risk, 80)
        elif alert.severity == "high":
            risk = max(risk, 60)

    for rule in ACTION_RULES:
        if rule["agent_type"] != alert.agent_type:
            continue
        if risk < rule["min_risk"]:
            continue
        if not _metadata_matches(alert.metadata_json, rule.get("metadata_match")):
            continue

        auto_threshold = rule.get("auto_approve_if_confidence")
        auto_approved = False
        if auto_threshold is not None and confidence >= auto_threshold:
            auto_approved = True

        meta = alert.metadata_json or {}
        description = rule["details_template"].format(
            cdr_id=alert.cdr_id or meta.get("tower_id", "N/A")
        )

        action = Action(
            alert_id=alert.id,
            action_type=rule["action_type"],
            status="approved" if auto_approved else "pending_approval",
            auto_approved=auto_approved,
            approved_by="auto" if auto_approved else None,
            operator_id=getattr(alert, "operator_id", None) or "default",
            details={
                "description": description,
                "risk_score": risk,
                "confidence": confidence,
                "agent_type": alert.agent_type,
                "team": TEAM_MAP.get(rule["action_type"], "general"),
                "label": ACTION_LABELS.get(rule["action_type"], rule["action_type"]),
            },
        )
        db.session.add(action)
        created.append(action)

    if created:
        db.session.commit()

        for action in created:
            if action.auto_approved:
                _simulate_execution(action)

            socketio.emit("action_event", {
                "type": "action_created",
                "action": action.to_dict(),
            })

    return created


def _simulate_execution(action):
    """Execute an action — dispatch field techs or block SIMs when applicable, then auto-close the alert."""
    action.status = "executed"
    action.executed_at = datetime.utcnow()
    db.session.commit()

    logger.info(
        "ACTION EXECUTED [%s] alert=%d — %s (auto=%s)",
        action.action_type, action.alert_id,
        (action.details or {}).get("description", ""),
        action.auto_approved,
    )

    if action.action_type in ("schedule_maintenance", "reroute_traffic"):
        try:
            from app.services.dispatch_service import auto_dispatch
            auto_dispatch(action)
        except Exception:
            logger.exception("Auto-dispatch failed for action %d", action.id)

    if action.action_type == "block_sim":
        try:
            from app.services.sim_service import block_sim_for_action
            block_sim_for_action(action)
        except Exception:
            logger.exception("SIM block failed for action %d", action.id)

    # Auto-close the linked alert and its ticket once the action is executed
    if action.auto_approved:
        try:
            _auto_resolve_alert(action)
        except Exception:
            logger.exception("Auto-resolve failed for action %d", action.id)

    socketio.emit("action_event", {
        "type": "action_executed",
        "action": action.to_dict(),
    })


def _auto_resolve_alert(action):
    """Auto-close the alert and linked ticket after an auto-approved action executes."""
    from app.services.remediation_service import resolve_alert

    alert = db.session.get(Alert, action.alert_id)
    if not alert:
        return

    resolve_alert(
        alert,
        action.action_type,
        username="auto_engine",
        auto=True,
        note=f"Auto-resolved by {action.action_type} (confidence: {(action.details or {}).get('confidence', 'N/A')})",
    )
    db.session.commit()
    logger.info("AUTO-RESOLVED alert %d via action %s", alert.id, action.action_type)


def execute_action(action_id):
    """Execute a previously approved action."""
    action = db.session.get(Action, action_id)
    if not action:
        return None, "Action not found"
    if action.status not in ("approved", "pending_approval"):
        return None, f"Action cannot be executed (status: {action.status})"

    if action.status == "pending_approval":
        action.status = "approved"
        action.approved_by = "manual"

    _simulate_execution(action)
    return action, None


def approve_action(action_id, username="operator"):
    """Approve a pending action and execute it."""
    action = db.session.get(Action, action_id)
    if not action:
        return None, "Action not found"
    if action.status != "pending_approval":
        return None, f"Action is not pending (status: {action.status})"

    action.status = "approved"
    action.approved_by = username
    db.session.commit()

    _simulate_execution(action)
    return action, None


def reject_action(action_id, username="operator"):
    """Reject a pending action."""
    action = db.session.get(Action, action_id)
    if not action:
        return None, "Action not found"
    if action.status != "pending_approval":
        return None, f"Action is not pending (status: {action.status})"

    action.status = "rejected"
    action.approved_by = username
    db.session.commit()

    socketio.emit("action_event", {
        "type": "action_rejected",
        "action": action.to_dict(),
    })

    return action, None
