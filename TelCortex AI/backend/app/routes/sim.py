import logging
from flask import Blueprint, request
from app.services.sim_service import (
    provision_sim, activate_sim, suspend_sim, block_sim,
    deactivate_sim, get_sim_status, get_sims, get_sim_stats,
    seed_sims_from_cdrs,
)
from app.utils.helpers import api_response
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

sim_bp = Blueprint("sim", __name__)


@sim_bp.route("/", methods=["GET"])
def list_sims():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    status = request.args.get("status")
    sim_type = request.args.get("sim_type")
    search = request.args.get("search")

    oid = get_operator_id()
    result = get_sims(page=page, per_page=per_page, status=status, sim_type=sim_type, search=search, operator_id=oid)
    return api_response(data=result)


@sim_bp.route("/provision", methods=["POST"])
def provision():
    data = request.get_json(silent=True) or {}
    sim, err = provision_sim(data)
    if err:
        return api_response(message=err, status=400)
    return api_response(data=sim.to_dict(), message="SIM provisioned", status=201)


@sim_bp.route("/lookup/<identifier>", methods=["GET"])
def lookup(identifier):
    result = get_sim_status(identifier)
    if not result:
        return api_response(message="SIM not found", status=404)
    return api_response(data=result)


@sim_bp.route("/<iccid>/activate", methods=["POST"])
def activate(iccid):
    sim, err = activate_sim(iccid)
    if err:
        return api_response(message=err, status=400 if "Cannot" in err else 404)
    return api_response(data=sim.to_dict(), message="SIM activated")


@sim_bp.route("/<iccid>/suspend", methods=["POST"])
def suspend(iccid):
    data = request.get_json(silent=True) or {}
    sim, err = suspend_sim(iccid, data.get("reason", ""))
    if err:
        return api_response(message=err, status=404)
    return api_response(data=sim.to_dict(), message="SIM suspended")


@sim_bp.route("/<iccid>/block", methods=["POST"])
def block(iccid):
    data = request.get_json(silent=True) or {}
    sim, err = block_sim(iccid, data.get("reason", ""))
    if err:
        return api_response(message=err, status=404)
    return api_response(data=sim.to_dict(), message="SIM blocked")


@sim_bp.route("/<iccid>/deactivate", methods=["POST"])
def deactivate(iccid):
    sim, err = deactivate_sim(iccid)
    if err:
        return api_response(message=err, status=404)
    return api_response(data=sim.to_dict(), message="SIM deactivated")


@sim_bp.route("/stats", methods=["GET"])
def stats():
    result = get_sim_stats()
    return api_response(data=result)


@sim_bp.route("/seed-from-cdrs", methods=["POST"])
def seed_from_cdrs():
    body = request.get_json(silent=True) or {}
    batch_id = body.get("batch_id")
    summary = seed_sims_from_cdrs(batch_id=batch_id)
    return api_response(
        data=summary,
        message=f"Seeded {summary['created']} SIMs (skipped {summary['skipped']})",
    )
