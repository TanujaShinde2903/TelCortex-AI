import logging
from collections import Counter
from datetime import datetime, timedelta
from flask import Blueprint, request
from sqlalchemy import func
from app.extensions import db
from app.models.action import Action
from app.services.action_engine import approve_action, reject_action
from app.utils.helpers import api_response, paginate_query
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

actions_bp = Blueprint("actions", __name__)


@actions_bp.route("/", methods=["GET"])
def list_actions():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    status = request.args.get("status")
    action_type = request.args.get("action_type")

    oid = get_operator_id()
    query = Action.query.order_by(Action.created_at.desc())

    if oid:
        query = query.filter_by(operator_id=oid)
    if status:
        query = query.filter_by(status=status)
    if action_type:
        query = query.filter_by(action_type=action_type)

    result = paginate_query(query, page, per_page)
    return api_response(data=result)


@actions_bp.route("/<int:action_id>/approve", methods=["POST"])
def approve(action_id):
    body = request.get_json(silent=True) or {}
    username = body.get("username", "operator")
    action, err = approve_action(action_id, username=username)
    if err:
        return api_response(message=err, status=400)
    return api_response(data=action.to_dict(), message="Action approved and executed")


@actions_bp.route("/<int:action_id>/reject", methods=["POST"])
def reject(action_id):
    body = request.get_json(silent=True) or {}
    username = body.get("username", "operator")
    action, err = reject_action(action_id, username=username)
    if err:
        return api_response(message=err, status=400)
    return api_response(data=action.to_dict(), message="Action rejected")


@actions_bp.route("/recent-auto", methods=["GET"])
def recent_auto():
    """Last N auto-executed actions for the live automation feed on the dashboard."""
    limit = request.args.get("limit", 10, type=int)
    hours = request.args.get("hours", 1, type=int)
    cutoff = datetime.utcnow() - timedelta(hours=hours)

    oid = get_operator_id()
    q = Action.query.filter(
        Action.status == "executed",
        Action.auto_approved == True,  # noqa: E712
        Action.executed_at >= cutoff,
    )
    if oid:
        q = q.filter(Action.operator_id == oid)
    actions = q.order_by(Action.executed_at.desc()).limit(min(limit, 50)).all()

    counts = Counter(a.action_type for a in actions)
    return api_response(data={
        "actions": [a.to_dict() for a in actions],
        "summary": dict(counts),
        "total": len(actions),
        "hours": hours,
    })


@actions_bp.route("/stats", methods=["GET"])
def action_stats():
    oid = get_operator_id()
    st_q = db.session.query(Action.status, func.count(Action.id)).group_by(Action.status)
    ty_q = db.session.query(Action.action_type, func.count(Action.id)).group_by(Action.action_type)
    aa_q = Action.query.filter_by(auto_approved=True)
    tot_q = Action.query
    if oid:
        st_q = st_q.filter(Action.operator_id == oid)
        ty_q = ty_q.filter(Action.operator_id == oid)
        aa_q = aa_q.filter_by(operator_id=oid)
        tot_q = tot_q.filter_by(operator_id=oid)
    by_status = dict(st_q.all())
    by_type = dict(ty_q.all())
    pending = by_status.get("pending_approval", 0)
    auto_approved = aa_q.count()
    total = tot_q.count()

    return api_response(data={
        "by_status": by_status,
        "by_type": by_type,
        "pending_count": pending,
        "auto_approved_count": auto_approved,
        "total": total,
    })
