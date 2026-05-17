import logging
from flask import Blueprint, current_app
from app.services.notification_service import notification_service
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/test", methods=["POST"])
def test_notifications():
    enabled = str(current_app.config.get("NOTIFICATION_ENABLED", "false")).lower() in ("true", "1", "yes")

    results = notification_service.send_test()
    results["notification_enabled"] = enabled

    if not enabled:
        results["warning"] = "NOTIFICATION_ENABLED is false — notifications will not fire from the orchestrator. Test messages are still sent to configured channels."

    return api_response(
        data=results,
        message="Test notifications dispatched to configured channels",
    )


@notifications_bp.route("/config", methods=["GET"])
def notification_config():
    has_smtp = bool(current_app.config.get("SMTP_HOST")) and bool(current_app.config.get("SMTP_USER"))
    has_slack = bool(current_app.config.get("SLACK_WEBHOOK_URL"))
    has_webhook = bool(current_app.config.get("CUSTOM_WEBHOOK_URL"))
    enabled = str(current_app.config.get("NOTIFICATION_ENABLED", "false")).lower() in ("true", "1", "yes")

    recipients_raw = current_app.config.get("ALERT_EMAIL_RECIPIENTS", "")
    recipient_count = len([e for e in recipients_raw.split(",") if e.strip()]) if recipients_raw else 0

    return api_response(data={
        "enabled": enabled,
        "channels": {
            "email": {"configured": has_smtp, "recipients": recipient_count},
            "slack": {"configured": has_slack},
            "webhook": {"configured": has_webhook},
        },
        "routing": {
            "critical": ["email", "slack", "webhook"],
            "high": ["slack", "webhook"],
            "medium": ["webhook"],
        },
    })
