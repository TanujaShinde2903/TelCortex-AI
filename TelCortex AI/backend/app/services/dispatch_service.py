import logging
import random
from datetime import datetime, timedelta

from sqlalchemy import func

from app.extensions import db, socketio
from app.models.field_dispatch import FieldDispatch
from app.models.action import Action

logger = logging.getLogger(__name__)

DISPATCH_ACTION_TYPES = {"schedule_maintenance", "reroute_traffic"}

TECHNICIAN_POOL = [
    {"id": "TECH-001", "name": "Carlos Rivera"},
    {"id": "TECH-002", "name": "Priya Sharma"},
    {"id": "TECH-003", "name": "James Mitchell"},
    {"id": "TECH-004", "name": "Sarah Chen"},
    {"id": "TECH-005", "name": "Ahmed Hassan"},
    {"id": "TECH-006", "name": "Maria Santos"},
    {"id": "TECH-007", "name": "David Kim"},
    {"id": "TECH-008", "name": "Elena Volkov"},
]

ACTION_TO_DISPATCH_TYPE = {
    "schedule_maintenance": "maintenance",
    "reroute_traffic": "emergency_repair",
}

ACTION_TO_PRIORITY = {
    "schedule_maintenance": "P3",
    "reroute_traffic": "P1",
}


def auto_dispatch(action: Action) -> FieldDispatch | None:
    if action.action_type not in DISPATCH_ACTION_TYPES:
        return None

    details = action.details or {}
    tower_id = details.get("tower_id")
    if not tower_id and action.alert:
        tower_id = (action.alert.metadata_json or {}).get("tower_id")

    available = [t for t in TECHNICIAN_POOL if not _is_busy(t["id"])]
    if not available:
        available = TECHNICIAN_POOL
    tech = random.choice(available)

    op_dispatch = (
        getattr(action, "operator_id", None)
        or (getattr(action.alert, "operator_id", None) if action.alert else None)
        or "default"
    )

    dispatch = FieldDispatch(
        action_id=action.id,
        technician_name=tech["name"],
        technician_id=tech["id"],
        tower_id=tower_id,
        dispatch_type=ACTION_TO_DISPATCH_TYPE.get(action.action_type, "inspection"),
        status="dispatched",
        priority=ACTION_TO_PRIORITY.get(action.action_type, "P3"),
        estimated_arrival=datetime.utcnow() + timedelta(minutes=random.randint(15, 90)),
        operator_id=op_dispatch,
    )
    db.session.add(dispatch)
    db.session.commit()

    socketio.emit("dispatch_event", {
        "type": "dispatch_created",
        "dispatch": dispatch.to_dict(),
    })

    logger.info(
        "Auto-dispatched %s (%s) to tower %s for action %d",
        tech["name"], dispatch.dispatch_type, tower_id, action.id,
    )
    return dispatch


def _is_busy(technician_id: str) -> bool:
    active = FieldDispatch.query.filter(
        FieldDispatch.technician_id == technician_id,
        FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]),
    ).count()
    return active > 0


def get_dispatches(status=None, tower_id=None, page=1, per_page=50, operator_id=None):
    query = FieldDispatch.query.order_by(FieldDispatch.created_at.desc())

    if operator_id and operator_id != "default":
        query = query.filter(FieldDispatch.operator_id == operator_id)
    if status:
        query = query.filter(FieldDispatch.status == status)
    if tower_id:
        query = query.filter(FieldDispatch.tower_id == tower_id)

    page = max(1, page)
    per_page = min(100, max(1, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return {
        "items": [d.to_dict() for d in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }


def update_dispatch_status(dispatch_id: int, new_status: str, notes: str = "") -> tuple:
    dispatch = db.session.get(FieldDispatch, dispatch_id)
    if not dispatch:
        return None, "Dispatch not found"

    valid = {"dispatched", "en_route", "on_site", "completed", "cancelled"}
    if new_status not in valid:
        return None, f"Invalid status. Must be one of: {', '.join(sorted(valid))}"

    dispatch.status = new_status

    if new_status == "on_site" and not dispatch.actual_arrival:
        dispatch.actual_arrival = datetime.utcnow()
    elif new_status == "completed":
        dispatch.completed_at = datetime.utcnow()
        if notes:
            dispatch.completion_notes = notes
    elif new_status == "cancelled":
        if notes:
            dispatch.completion_notes = notes

    db.session.commit()

    socketio.emit("dispatch_event", {
        "type": "dispatch_updated",
        "dispatch": dispatch.to_dict(),
    })

    return dispatch, None


def get_dispatch_summary() -> dict:
    by_status = dict(
        db.session.query(FieldDispatch.status, func.count(FieldDispatch.id))
        .group_by(FieldDispatch.status)
        .all()
    )

    by_type = dict(
        db.session.query(FieldDispatch.dispatch_type, func.count(FieldDispatch.id))
        .group_by(FieldDispatch.dispatch_type)
        .all()
    )

    completed = FieldDispatch.query.filter_by(status="completed").filter(
        FieldDispatch.completed_at.isnot(None),
        FieldDispatch.created_at.isnot(None),
    ).all()

    avg_resolution_minutes = 0
    if completed:
        deltas = [(d.completed_at - d.created_at).total_seconds() / 60 for d in completed]
        avg_resolution_minutes = round(sum(deltas) / len(deltas), 1)

    active = sum(v for k, v in by_status.items() if k in ("dispatched", "en_route", "on_site"))
    total = FieldDispatch.query.count()

    return {
        "total": total,
        "active": active,
        "by_status": by_status,
        "by_type": by_type,
        "avg_resolution_minutes": avg_resolution_minutes,
        "technicians_busy": _count_busy_techs(),
        "technicians_total": len(TECHNICIAN_POOL),
    }


def _count_busy_techs() -> int:
    busy = (
        db.session.query(FieldDispatch.technician_id)
        .filter(FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]))
        .distinct()
        .count()
    )
    return busy


def get_dispatches_for_tower(tower_id: str) -> list[dict]:
    active = FieldDispatch.query.filter(
        FieldDispatch.tower_id == tower_id,
        FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]),
    ).order_by(FieldDispatch.created_at.desc()).all()
    return [d.to_dict() for d in active]
