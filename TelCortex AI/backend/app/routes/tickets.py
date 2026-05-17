import logging
from datetime import datetime, timedelta
from flask import Blueprint, request
from sqlalchemy import func
from app.extensions import db, socketio
from app.models.alert import Alert
from app.models.ticket import Ticket, SLA_TARGETS
from app.services.remediation_service import (
    available_actions_for_alert,
    execute_action,
    history_for_alert,
)
from app.services.ticket_service import get_tickets, resolve_ticket
from app.utils.helpers import api_response
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

tickets_bp = Blueprint("tickets", __name__)


@tickets_bp.route("", methods=["GET"])
def list_tickets():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    status = request.args.get("status")
    team = request.args.get("team")
    priority = request.args.get("priority")

    oid = get_operator_id()
    result = get_tickets(page=page, per_page=per_page, status=status, team=team, priority=priority, operator_id=oid)
    return api_response(data=result)


@tickets_bp.route("/<int:ticket_id>", methods=["GET"])
def get_ticket(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return api_response(message="Ticket not found", status=404)
    return api_response(data=ticket.to_dict())


@tickets_bp.route("/<int:ticket_id>", methods=["PATCH"])
def update_ticket(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return api_response(message="Ticket not found", status=404)

    data = request.get_json(silent=True) or {}

    allowed_statuses = {"open", "in_progress", "resolved", "closed"}
    allowed_teams = {"network_ops", "fraud_team", "revenue_assurance", "qos_team"}
    allowed_priorities = {"P1", "P2", "P3", "P4"}

    if "status" in data and data["status"] in allowed_statuses:
        ticket.status = data["status"]
    if "assigned_team" in data and data["assigned_team"] in allowed_teams:
        ticket.assigned_team = data["assigned_team"]
    if "priority" in data and data["priority"] in allowed_priorities:
        ticket.priority = data["priority"]

    db.session.commit()
    return api_response(data=ticket.to_dict(), message="Ticket updated")


@tickets_bp.route("/<int:ticket_id>/resolve", methods=["POST"])
def resolve(ticket_id):
    data = request.get_json(silent=True) or {}
    notes = data.get("notes", "")

    ticket = resolve_ticket(ticket_id, notes)
    if not ticket:
        return api_response(message="Ticket not found", status=404)

    return api_response(data=ticket.to_dict(), message="Ticket resolved")


@tickets_bp.route("/<int:ticket_id>/acknowledge", methods=["POST"])
def acknowledge_ticket(ticket_id):
    """Mark a ticket as acknowledged - starts the MTTA clock measurement."""
    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return api_response(message="Ticket not found", status=404)

    if ticket.acknowledged_at:
        return api_response(
            data=ticket.to_dict(),
            message=f"Already acknowledged by {ticket.acknowledged_by}",
        )

    body = request.get_json(silent=True) or {}
    username = body.get("username", "operator")

    ticket.acknowledged_at = datetime.utcnow()
    ticket.acknowledged_by = username
    if ticket.status == "open":
        ticket.status = "in_progress"
    db.session.commit()

    socketio.emit("ticket_event", {"type": "ticket_acknowledged", "ticket": ticket.to_dict()})

    return api_response(
        data=ticket.to_dict(),
        message=f"Ticket acknowledged (MTTA: {ticket.mtta_minutes} min)",
    )


@tickets_bp.route("/<int:ticket_id>/actions", methods=["GET"])
def list_ticket_actions(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return api_response(message="Ticket not found", status=404)
    alert = db.session.get(Alert, ticket.alert_id) if ticket.alert_id else None
    if not alert:
        return api_response(message="Linked alert not found for this ticket", status=404)

    return api_response(data={
        "available": available_actions_for_alert(alert),
        "history": history_for_alert(alert),
        "ticket_resolved": ticket.status in ("resolved", "closed"),
        "alert_resolved": alert.is_resolved,
    })


@tickets_bp.route("/<int:ticket_id>/take-action", methods=["POST"])
def take_ticket_action(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return api_response(message="Ticket not found", status=404)
    alert = db.session.get(Alert, ticket.alert_id) if ticket.alert_id else None
    if not alert:
        return api_response(message="Linked alert not found for this ticket", status=404)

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
        data={
            "action": action.to_dict() if action else None,
            "ticket_resolved": ticket.status in ("resolved", "closed"),
            "alert_resolved": alert.is_resolved,
        },
        message=summary or f"Action {action_type} executed",
    )


@tickets_bp.route("/stats", methods=["GET"])
def ticket_stats():
    hours = request.args.get("hours", 24, type=int)
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    oid = get_operator_id()

    base_q = Ticket.query
    if oid:
        base_q = base_q.filter_by(operator_id=oid)

    st_q = db.session.query(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
    tm_q = db.session.query(Ticket.assigned_team, func.count(Ticket.id)).group_by(Ticket.assigned_team)
    pr_q = db.session.query(Ticket.priority, func.count(Ticket.id)).group_by(Ticket.priority)
    if oid:
        st_q = st_q.filter(Ticket.operator_id == oid)
        tm_q = tm_q.filter(Ticket.operator_id == oid)
        pr_q = pr_q.filter(Ticket.operator_id == oid)

    by_status = dict(st_q.all())
    by_team = dict(tm_q.all())
    by_priority = dict(pr_q.all())

    total = base_q.count()
    open_count = by_status.get("open", 0) + by_status.get("in_progress", 0)

    # MTTA / MTTR / SLA breach computation for the window
    window_tickets = base_q.filter(Ticket.created_at >= cutoff).all()
    mttas, mttrs = [], []
    sla_breaches_by_priority = {"P1": 0, "P2": 0, "P3": 0, "P4": 0}
    sla_breach_total = 0

    for t in window_tickets:
        priority = (t.priority or "P3").upper()
        mtta_target, mttr_target = SLA_TARGETS.get(priority, (60, 480))

        if t.acknowledged_at and t.created_at:
            mtta = (t.acknowledged_at - t.created_at).total_seconds() / 60.0
            mttas.append(mtta)
            if mtta > mtta_target:
                sla_breaches_by_priority[priority] = sla_breaches_by_priority.get(priority, 0) + 1
                sla_breach_total += 1

        if t.resolved_at and t.created_at:
            mttr = (t.resolved_at - t.created_at).total_seconds() / 60.0
            mttrs.append(mttr)
            if mttr > mttr_target:
                sla_breaches_by_priority[priority] = sla_breaches_by_priority.get(priority, 0) + 1
                sla_breach_total += 1

    return api_response(data={
        "total": total,
        "open": open_count,
        "by_status": by_status,
        "by_team": by_team,
        "by_priority": by_priority,
        "hours": hours,
        "avg_mtta_minutes": round(sum(mttas) / len(mttas), 1) if mttas else None,
        "avg_mttr_minutes": round(sum(mttrs) / len(mttrs), 1) if mttrs else None,
        "sla_breach_count": sla_breach_total,
        "sla_breaches_by_priority": sla_breaches_by_priority,
        "tickets_in_window": len(window_tickets),
        "sla_targets": {p: {"mtta_minutes": m, "mttr_minutes": r} for p, (m, r) in SLA_TARGETS.items()},
    })
