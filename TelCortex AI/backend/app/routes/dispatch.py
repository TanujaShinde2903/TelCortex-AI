import logging
from flask import Blueprint, request
from app.services.dispatch_service import (
    get_dispatches, update_dispatch_status, get_dispatch_summary,
    get_dispatches_for_tower, send_dispatch_email,
)
from app.utils.helpers import api_response
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

dispatch_bp = Blueprint("dispatch", __name__)


@dispatch_bp.route("/", methods=["GET"])
def list_dispatches():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    status = request.args.get("status")
    tower_id = request.args.get("tower_id")

    oid = get_operator_id()
    result = get_dispatches(status=status, tower_id=tower_id, page=page, per_page=per_page, operator_id=oid)
    return api_response(data=result)


@dispatch_bp.route("/<int:dispatch_id>", methods=["PATCH"])
def update_status(dispatch_id):
    data = request.get_json(silent=True) or {}
    new_status = data.get("status", "")
    notes = data.get("notes", "")

    if not new_status:
        return api_response(message="status is required", status=400)

    dispatch, err = update_dispatch_status(dispatch_id, new_status, notes)
    if err:
        return api_response(message=err, status=400 if "Invalid" in err else 404)
    return api_response(data=dispatch.to_dict(), message="Dispatch updated")


@dispatch_bp.route("/summary", methods=["GET"])
def summary():
    result = get_dispatch_summary()
    return api_response(data=result)


@dispatch_bp.route("/tower/<tower_id>", methods=["GET"])
def tower_dispatches(tower_id):
    dispatches = get_dispatches_for_tower(tower_id)
    return api_response(data=dispatches)


@dispatch_bp.route("/<int:dispatch_id>/notify", methods=["POST"])
def notify_technician(dispatch_id):
    """
    Manually (re)send the dispatch briefing email to the assigned technician.
    Accepts an optional JSON body: { "technician_email": "override@example.com" }
    """
    from app.models.field_dispatch import FieldDispatch
    from app.extensions import db

    dispatch = db.session.get(FieldDispatch, dispatch_id)
    if not dispatch:
        return api_response(message="Dispatch not found", status=404)

    body = request.get_json(silent=True) or {}
    override_email = body.get("technician_email", "").strip() or None
    if override_email:
        dispatch.technician_email = override_email
        db.session.commit()

    sent = send_dispatch_email(dispatch)
    return api_response(
        data={
            "dispatch_id": dispatch_id,
            "technician": dispatch.technician_name,
            "email": dispatch.technician_email,
            "smtp_queued": sent,
            "email_sent_at": dispatch.email_sent_at.isoformat() if dispatch.email_sent_at else None,
        },
        message="Email queued" if sent else "Email marked (SMTP not configured)",
    )
