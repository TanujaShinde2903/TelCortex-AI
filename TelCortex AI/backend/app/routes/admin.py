import logging
from flask import Blueprint
from app.services.retention_service import cleanup_old_data, get_retention_stats
from app.utils.helpers import api_response
from app.utils.auth_decorators import role_required

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/retention-stats", methods=["GET"])
def retention_stats():
    stats = get_retention_stats()
    return api_response(data=stats)


@admin_bp.route("/cleanup", methods=["POST"])
@role_required("admin")
def run_cleanup():
    result = cleanup_old_data()
    return api_response(data=result, message=f"Cleanup complete — {result['total_deleted']} records removed")
