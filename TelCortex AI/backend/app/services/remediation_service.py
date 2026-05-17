"""Operator-driven remediation engine.

Bridges the alert/ticket UI to concrete remediations: blocks SIMs, dispatches
field technicians, holds billing, runs retention offers, etc. Every executed
remediation produces an Action row, fans out the relevant socket events, and
auto-resolves the alert plus its linked ticket so the operator sees the issue
disappear from the queue.
"""

from __future__ import annotations

import logging
import random
from datetime import datetime, timedelta
from typing import Any

from app.extensions import db, socketio
from app.models.action import Action
from app.models.alert import Alert
from app.models.cdr import CDRRecord
from app.models.field_dispatch import FieldDispatch
from app.models.sim_card import SIMCard
from app.models.subscriber_profile import SubscriberProfile
from app.models.ticket import Ticket
from app.services.dispatch_service import TECHNICIAN_POOL

logger = logging.getLogger(__name__)


# ── Action catalog ─────────────────────────────────────────────────────────

ACTION_DEFS: dict[str, dict[str, str]] = {
    "block_sim": {
        "label": "Block SIM",
        "category": "fraud",
        "description": "Permanently block the SIM card on this CDR — stops all traffic immediately.",
    },
    "block_number": {
        "label": "Block Number",
        "category": "fraud",
        "description": "Block the destination number from the network — prevents further premium-rate calls.",
    },
    "dispatch_field_tech": {
        "label": "Dispatch Field Tech",
        "category": "network",
        "description": "Send a technician to the affected tower for on-site inspection.",
    },
    "schedule_maintenance": {
        "label": "Schedule Maintenance",
        "category": "network",
        "description": "Book the next maintenance window for this tower.",
    },
    "reroute_traffic": {
        "label": "Reroute Traffic",
        "category": "network",
        "description": "Shift traffic to neighbouring towers while the issue is investigated.",
    },
    "hold_billing": {
        "label": "Hold Billing",
        "category": "revenue",
        "description": "Place a billing hold on this subscriber pending revenue review.",
    },
    "audit_subscriber": {
        "label": "Audit Subscriber",
        "category": "revenue",
        "description": "Open a tariff/rating audit for this subscriber.",
    },
    "compensate_customer": {
        "label": "Compensate Customer",
        "category": "qos",
        "description": "Apply an SLA-breach credit to the customer's account.",
    },
    "offer_retention": {
        "label": "Send Retention Offer",
        "category": "churn",
        "description": "Trigger the retention workflow with a personalised offer.",
    },
    "escalate_priority": {
        "label": "Escalate Priority",
        "category": "fraud",
        "description": "Hand off to the fraud-investigations team for deep review.",
    },
}


# ── Public API ─────────────────────────────────────────────────────────────

def available_actions_for_alert(alert: Alert) -> list[dict[str, str]]:
    """Return the list of remediation buttons sensible for this alert."""
    metadata = alert.metadata_json or {}
    agent_type = (alert.agent_type or "").lower()
    fraud_type = str(metadata.get("fraud_type") or "").lower()
    anomaly_type = str(metadata.get("anomaly_type") or "").lower()
    qos_grade = str(metadata.get("qos_grade") or "").upper()

    types: list[str] = []

    if agent_type == "fraud_detection":
        if fraud_type in ("sim_box", "bypass_fraud"):
            types += ["block_sim", "escalate_priority"]
        elif fraud_type in ("premium_rate_abuse", "premium_rate"):
            types += ["block_number", "block_sim"]
        elif fraud_type in ("rapid_sequential", "abnormal_duration", "behavioral_deviation"):
            types += ["block_sim", "audit_subscriber"]
        else:
            types += ["block_sim", "audit_subscriber"]

    elif agent_type == "network_anomaly":
        if anomaly_type in ("signal_degradation", "subscriber_signal_drop", "quality_degradation"):
            types += ["dispatch_field_tech", "schedule_maintenance"]
        elif anomaly_type == "congestion":
            types += ["reroute_traffic", "schedule_maintenance"]
        elif anomaly_type in ("call_drop", "connection_failure"):
            types += ["dispatch_field_tech", "reroute_traffic"]
        else:
            types += ["dispatch_field_tech", "reroute_traffic"]

    elif agent_type == "revenue_leakage":
        types += ["hold_billing", "audit_subscriber"]

    elif agent_type == "qos_monitor":
        if qos_grade in ("D", "F"):
            types += ["compensate_customer", "schedule_maintenance"]
        else:
            types += ["schedule_maintenance"]

    elif agent_type == "churn_prediction":
        types += ["offer_retention"]

    elif agent_type in ("correlation_engine", "timeseries_analyzer"):
        types += ["dispatch_field_tech", "escalate_priority"]

    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for t in types:
        if t in seen or t not in ACTION_DEFS:
            continue
        seen.add(t)
        d = ACTION_DEFS[t]
        out.append({
            "type": t,
            "label": d["label"],
            "category": d["category"],
            "description": d["description"],
        })
    return out


def history_for_alert(alert: Alert) -> list[dict]:
    actions = (
        Action.query.filter_by(alert_id=alert.id)
        .order_by(Action.created_at.desc())
        .all()
    )
    return [a.to_dict() for a in actions]


def execute_action(
    alert: Alert,
    action_type: str,
    params: dict | None = None,
    username: str = "operator",
) -> tuple[Action | None, str | None]:
    """Run the chosen remediation. Returns (action, error_message)."""
    if action_type not in ACTION_DEFS:
        return None, f"Unknown action_type '{action_type}'"

    params = params or {}
    cdr: CDRRecord | None = (
        db.session.get(CDRRecord, alert.cdr_id) if alert.cdr_id else None
    )

    handler = _HANDLERS.get(action_type)
    if not handler:
        return None, f"No handler registered for '{action_type}'"

    action = Action(
        alert_id=alert.id,
        action_type=action_type,
        status="executed",
        auto_approved=False,
        approved_by=username,
        executed_at=datetime.utcnow(),
        details={**ACTION_DEFS[action_type], "operator": username},
    )
    db.session.add(action)
    db.session.flush()  # gives action.id for linking dispatches/etc.

    try:
        result_details = handler(alert, cdr, params, action)
    except Exception as exc:
        db.session.rollback()
        logger.exception("Remediation handler %s failed", action_type)
        return None, f"{action_type} failed: {exc}"

    action.details = {**(action.details or {}), **(result_details or {})}

    resolve_alert(alert, action_type, username=username, auto=False)

    db.session.commit()

    socketio.emit("action_event", {"type": "action_executed", "action": action.to_dict()})

    return action, None


# ── Handlers ───────────────────────────────────────────────────────────────

def _resolve_sim_for_alert(cdr: CDRRecord | None, params: dict) -> SIMCard | None:
    iccid = (params or {}).get("iccid")
    if iccid:
        sim = SIMCard.query.filter_by(iccid=iccid).first()
        if sim:
            return sim
    if cdr:
        if getattr(cdr, "imsi", None):
            sim = SIMCard.query.filter_by(imsi=cdr.imsi).first()
            if sim:
                return sim
        if getattr(cdr, "caller_number", None):
            sim = SIMCard.query.filter_by(msisdn=cdr.caller_number).first()
            if sim:
                return sim
    return None


def _handle_block_sim(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    sim = _resolve_sim_for_alert(cdr, params)
    if not sim:
        raise ValueError("No SIM found for this alert (missing IMSI/MSISDN)")
    sim.status = "blocked"
    sim.blocked_at = datetime.utcnow()
    sim.blocked_reason = params.get("reason") or f"Blocked from alert #{alert.id} ({alert.agent_type})"
    db.session.flush()
    socketio.emit("sim_event", {"type": "sim_blocked", "sim": sim.to_dict()})
    return {
        "iccid": sim.iccid,
        "msisdn": sim.msisdn,
        "summary": f"SIM {sim.iccid} blocked",
    }


def _handle_block_number(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    target = params.get("number") or (cdr.callee_number if cdr else None)
    if not target:
        raise ValueError("No callee number available to block")
    return {
        "blocked_number": target,
        "summary": f"Number {target} added to network blocklist",
    }


def _handle_dispatch(
    alert: Alert,
    cdr: CDRRecord | None,
    params: dict,
    action: Action,
    dispatch_type: str,
    priority: str,
) -> dict:
    tower_id = (
        params.get("tower_id")
        or (alert.metadata_json or {}).get("tower_id")
        or (cdr.cell_tower_id if cdr else None)
    )
    if not tower_id:
        raise ValueError("No tower_id available for dispatch")

    busy_techs = {
        d.technician_id for d in FieldDispatch.query.filter(
            FieldDispatch.status.in_(["dispatched", "en_route", "on_site"])
        ).all()
    }
    available = [t for t in TECHNICIAN_POOL if t["id"] not in busy_techs] or list(TECHNICIAN_POOL)
    tech = random.choice(available)

    dispatch = FieldDispatch(
        action_id=action.id,
        technician_name=tech["name"],
        technician_id=tech["id"],
        tower_id=tower_id,
        dispatch_type=dispatch_type,
        status="dispatched",
        priority=priority,
        estimated_arrival=datetime.utcnow() + timedelta(minutes=random.randint(15, 90)),
    )
    db.session.add(dispatch)
    db.session.flush()
    socketio.emit("dispatch_event", {"type": "dispatch_created", "dispatch": dispatch.to_dict()})
    return {
        "tower_id": tower_id,
        "technician_id": tech["id"],
        "technician_name": tech["name"],
        "dispatch_id": dispatch.id,
        "dispatch_type": dispatch_type,
        "priority": priority,
        "summary": f"{tech['name']} ({tech['id']}) dispatched to {tower_id}",
    }


def _handle_dispatch_field_tech(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    return _handle_dispatch(alert, cdr, params, action, dispatch_type="inspection", priority="P2")


def _handle_schedule_maintenance(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    return _handle_dispatch(alert, cdr, params, action, dispatch_type="maintenance", priority="P3")


def _handle_reroute_traffic(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    return _handle_dispatch(alert, cdr, params, action, dispatch_type="emergency_repair", priority="P1")


def _handle_hold_billing(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    subscriber = (cdr.caller_number if cdr else None) or params.get("subscriber_id") or "unknown"
    estimated = (alert.metadata_json or {}).get("estimated_loss")
    return {
        "subscriber_id": subscriber,
        "estimated_loss": estimated,
        "summary": f"Billing hold placed on {subscriber}",
    }


def _handle_audit_subscriber(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    subscriber = (cdr.caller_number if cdr else None) or params.get("subscriber_id") or "unknown"
    return {
        "subscriber_id": subscriber,
        "summary": f"Tariff audit opened for {subscriber}",
    }


def _handle_compensate_customer(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    subscriber = (cdr.caller_number if cdr else None) or params.get("subscriber_id") or "unknown"
    credit = float(params.get("credit_amount") or 50.0)
    return {
        "subscriber_id": subscriber,
        "credit_amount": credit,
        "summary": f"SLA credit of \u20b9{credit:.0f} issued to {subscriber}",
    }


def _handle_offer_retention(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    subscriber = (cdr.caller_number if cdr else None) or params.get("subscriber_id") or "unknown"
    if subscriber and subscriber != "unknown":
        profile = SubscriberProfile.query.filter_by(subscriber_id=subscriber).first()
        if profile:
            profile.last_seen = datetime.utcnow()
            db.session.flush()
    offer = params.get("offer") or "10% loyalty discount + 5GB bonus data for 3 months"
    return {
        "subscriber_id": subscriber,
        "offer": offer,
        "summary": f"Retention offer sent to {subscriber}",
    }


def _handle_escalate_priority(alert: Alert, cdr: CDRRecord | None, params: dict, action: Action) -> dict:
    alert.severity = "critical"
    return {
        "summary": "Alert escalated to critical and routed to fraud-investigations team",
    }


_HANDLERS: dict[str, Any] = {
    "block_sim": _handle_block_sim,
    "block_number": _handle_block_number,
    "dispatch_field_tech": _handle_dispatch_field_tech,
    "schedule_maintenance": _handle_schedule_maintenance,
    "reroute_traffic": _handle_reroute_traffic,
    "hold_billing": _handle_hold_billing,
    "audit_subscriber": _handle_audit_subscriber,
    "compensate_customer": _handle_compensate_customer,
    "offer_retention": _handle_offer_retention,
    "escalate_priority": _handle_escalate_priority,
}


# ── Resolution helper (single shared path) ─────────────────────────────────

def resolve_alert(
    alert: Alert,
    action_type: str,
    username: str = "system",
    auto: bool = False,
    note: str | None = None,
) -> None:
    """Single resolution point for all paths.

    Sets every field consistently regardless of whether resolution is triggered
    by the auto-engine, a manual operator action, or a ticket close.
    """
    if alert.is_resolved:
        return  # idempotent — don't overwrite timestamps on double-resolution

    alert.is_resolved = True
    alert.resolved_at = datetime.utcnow()
    alert.auto_resolved = auto
    alert.resolution_note = note or f"Resolved by '{action_type}' ({username})"

    ticket = Ticket.query.filter_by(alert_id=alert.id).first()
    if ticket and ticket.status not in ("resolved", "closed"):
        ticket.status = "resolved"
        ticket.resolved_at = datetime.utcnow()
        existing = ticket.resolution_notes or ""
        ticket.resolution_notes = (
            existing + f"\nResolved via '{action_type}' by {username}"
        ).strip()
        socketio.emit("ticket_event", {"type": "ticket_resolved", "ticket": ticket.to_dict()})

    socketio.emit("remediation_completed", {
        "alert_id": alert.id,
        "action_type": action_type,
        "resolved_at": alert.resolved_at.isoformat(),
        "agent_type": alert.agent_type,
        "auto_resolved": auto,
    })
    socketio.emit("alert_event", {"type": "alert_resolved", "alert": alert.to_dict()})
