"""
Retention Campaign API - /api/retention/*

Endpoints:
    POST /api/retention/campaigns/generate          - generate for one subscriber
    POST /api/retention/campaigns/generate-bulk     - generate for all high-risk subscribers
    GET  /api/retention/campaigns                   - list with filters
    GET  /api/retention/campaigns/<id>              - get single campaign
    PUT  /api/retention/campaigns/<id>/approve      - approve
    PUT  /api/retention/campaigns/<id>/reject       - reject
    PUT  /api/retention/campaigns/<id>/edit         - edit email content
    POST /api/retention/campaigns/<id>/send         - send email
    POST /api/retention/campaigns/<id>/feedback     - record outcome
    GET  /api/retention/stats                       - summary stats
"""
from __future__ import annotations

import logging
from flask import Blueprint, jsonify, request
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

retention_bp = Blueprint("retention", __name__)


def _parse_int(val, default: int) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ #
# POST /api/retention/campaigns/generate                               #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/generate", methods=["POST"])
def generate_one():
    """Generate a retention campaign for a single subscriber."""
    from app.services.retention_email_service import generate_campaign

    body = request.get_json(silent=True) or {}
    subscriber_id = body.get("subscriber_id", "").strip()
    if not subscriber_id:
        return jsonify({"status": "error", "message": "subscriber_id is required"}), 400

    operator_id = get_operator_id() or "default"
    subscriber_email = body.get("subscriber_email", "").strip() or None

    try:
        campaign = generate_campaign(subscriber_id, operator_id, subscriber_email)
        return jsonify({"status": "ok", "data": campaign.to_dict()}), 201
    except Exception as exc:
        logger.exception("[RETENTION] generate_one failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# POST /api/retention/campaigns/generate-bulk                          #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/generate-bulk", methods=["POST"])
def generate_bulk():
    """Generate campaigns for all high-risk subscribers without an existing campaign."""
    from app.services.retention_email_service import generate_bulk_campaigns

    body = request.get_json(silent=True) or {}
    limit = min(200, max(1, _parse_int(body.get("limit", 50), 50)))
    operator_id = get_operator_id() or "default"

    try:
        result = generate_bulk_campaigns(operator_id, limit=limit)
        return jsonify({"status": "ok", "data": result}), 202
    except Exception as exc:
        logger.exception("[RETENTION] generate_bulk failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/retention/campaigns                                         #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns", methods=["GET"])
def list_campaigns():
    """
    List campaigns.

    Query params:
        status    - pending | approved | rejected | sent  (optional)
        page      - int (default 1)
        per_page  - int (default 20, max 100)
    """
    from app.services.retention_email_service import list_campaigns as _list

    operator_id = get_operator_id() or "default"
    status = request.args.get("status", "").strip() or None
    page = max(1, _parse_int(request.args.get("page", "1"), 1))
    per_page = min(100, max(1, _parse_int(request.args.get("per_page", "20"), 20)))

    result = _list(operator_id, status=status, page=page, per_page=per_page)
    return jsonify({"status": "ok", "data": result}), 200


# ------------------------------------------------------------------ #
# GET /api/retention/campaigns/<id>                                    #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>", methods=["GET"])
def get_campaign(campaign_id: int):
    from app.services.retention_email_service import get_campaign as _get

    camp = _get(campaign_id)
    if not camp:
        return jsonify({"status": "not_found", "message": "Campaign not found"}), 404
    return jsonify({"status": "ok", "data": camp.to_dict()}), 200


# ------------------------------------------------------------------ #
# PUT /api/retention/campaigns/<id>/approve                            #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>/approve", methods=["PUT"])
def approve_campaign(campaign_id: int):
    from app.services.retention_email_service import approve_campaign as _approve

    body = request.get_json(silent=True) or {}
    notes = body.get("manager_notes", "").strip()

    try:
        camp = _approve(campaign_id, manager_notes=notes)
        return jsonify({"status": "ok", "data": camp.to_dict()}), 200
    except Exception as exc:
        logger.exception("[RETENTION] approve failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# PUT /api/retention/campaigns/<id>/reject                             #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>/reject", methods=["PUT"])
def reject_campaign(campaign_id: int):
    from app.services.retention_email_service import reject_campaign as _reject

    body = request.get_json(silent=True) or {}
    notes = body.get("manager_notes", "").strip()

    try:
        camp = _reject(campaign_id, manager_notes=notes)
        return jsonify({"status": "ok", "data": camp.to_dict()}), 200
    except Exception as exc:
        logger.exception("[RETENTION] reject failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# PUT /api/retention/campaigns/<id>/edit                               #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>/edit", methods=["PUT"])
def edit_campaign(campaign_id: int):
    from app.services.retention_email_service import edit_campaign as _edit

    body = request.get_json(silent=True) or {}
    try:
        camp = _edit(
            campaign_id,
            email_subject=body.get("email_subject"),
            email_body=body.get("email_body"),
            manager_notes=body.get("manager_notes"),
        )
        return jsonify({"status": "ok", "data": camp.to_dict()}), 200
    except Exception as exc:
        logger.exception("[RETENTION] edit failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# POST /api/retention/campaigns/<id>/send                              #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>/send", methods=["POST"])
def send_campaign(campaign_id: int):
    from app.services.retention_email_service import send_campaign as _send

    body = request.get_json(silent=True) or {}
    recipient_email = body.get("recipient_email", "").strip() or None

    try:
        result = _send(campaign_id, recipient_email=recipient_email)
        return jsonify({"status": "ok", "data": result}), 200
    except Exception as exc:
        logger.exception("[RETENTION] send failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# POST /api/retention/campaigns/<id>/feedback                          #
# ------------------------------------------------------------------ #

@retention_bp.route("/campaigns/<int:campaign_id>/feedback", methods=["POST"])
def campaign_feedback(campaign_id: int):
    from app.services.retention_email_service import record_feedback as _feedback

    body = request.get_json(silent=True) or {}
    feedback = body.get("feedback", "").strip()
    valid = {"offer_accepted", "retained", "churned", "no_response"}
    if feedback not in valid:
        return jsonify({
            "status": "error",
            "message": f"feedback must be one of: {', '.join(sorted(valid))}",
        }), 400

    try:
        camp = _feedback(campaign_id, feedback=feedback, notes=body.get("notes", ""))
        return jsonify({"status": "ok", "data": camp.to_dict()}), 200
    except Exception as exc:
        logger.exception("[RETENTION] feedback failed: %s", exc)
        return jsonify({"status": "error", "message": str(exc)}), 500


# ------------------------------------------------------------------ #
# GET /api/retention/stats                                             #
# ------------------------------------------------------------------ #

@retention_bp.route("/stats", methods=["GET"])
def campaign_stats():
    from app.services.retention_email_service import get_campaign_stats

    operator_id = get_operator_id() or "default"
    stats = get_campaign_stats(operator_id)
    return jsonify({"status": "ok", "data": stats}), 200
