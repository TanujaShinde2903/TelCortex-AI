import logging
from flask import Blueprint, request
from app.services.agent_config_service import (
    get_all_configs,
    get_config,
    get_config_record,
    update_config,
    toggle_agent,
    reset_defaults,
    seed_defaults,
    AGENT_DEFAULTS,
    THRESHOLD_META,
)
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

agent_config_bp = Blueprint("agent_config", __name__)


@agent_config_bp.route("/", methods=["GET"])
def list_configs():
    """Return all agent configurations with defaults and metadata."""
    configs = get_all_configs()
    return api_response(data=configs)


@agent_config_bp.route("/<agent_type>", methods=["GET"])
def get_single_config(agent_type):
    """Return config for a single agent type."""
    if agent_type not in AGENT_DEFAULTS:
        return api_response(message=f"Unknown agent type: {agent_type}", status=404)

    record = get_config_record(agent_type)
    thresholds = get_config(agent_type)

    data = {
        "agent_type": agent_type,
        "thresholds": thresholds,
        "defaults": AGENT_DEFAULTS[agent_type],
        "meta": THRESHOLD_META.get(agent_type, {}),
        "is_enabled": record.is_enabled if record else True,
        "updated_at": record.updated_at.isoformat() if record and record.updated_at else None,
        "updated_by": record.updated_by if record else None,
    }
    return api_response(data=data)


@agent_config_bp.route("/<agent_type>", methods=["PUT"])
def update_single_config(agent_type):
    """Update thresholds for a single agent."""
    if agent_type not in AGENT_DEFAULTS:
        return api_response(message=f"Unknown agent type: {agent_type}", status=404)

    body = request.get_json(silent=True) or {}
    thresholds = body.get("thresholds")
    if not thresholds or not isinstance(thresholds, dict):
        return api_response(message="'thresholds' dict is required", status=400)

    username = body.get("username", "admin")
    cfg = update_config(agent_type, thresholds, username)

    if "is_enabled" in body:
        toggle_agent(agent_type, bool(body["is_enabled"]), username)

    logger.info("Config updated for %s by %s", agent_type, username)
    return api_response(data=cfg.to_dict(), message=f"Config updated for {agent_type}")


@agent_config_bp.route("/<agent_type>/toggle", methods=["POST"])
def toggle_single_agent(agent_type):
    """Enable or disable an agent."""
    if agent_type not in AGENT_DEFAULTS:
        return api_response(message=f"Unknown agent type: {agent_type}", status=404)

    body = request.get_json(silent=True) or {}
    enabled = body.get("is_enabled", True)
    username = body.get("username", "admin")
    cfg = toggle_agent(agent_type, enabled, username)
    if not cfg:
        return api_response(message="Config not found — run seed first", status=404)
    return api_response(data=cfg.to_dict(), message=f"{agent_type} {'enabled' if enabled else 'disabled'}")


@agent_config_bp.route("/reset", methods=["POST"])
def reset_all_configs():
    """Reset all agent configs to code defaults."""
    configs = reset_defaults()
    return api_response(data=configs, message="All configs reset to defaults")
