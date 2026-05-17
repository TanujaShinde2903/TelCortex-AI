import logging
from flask import Blueprint, request
from app.services.nl_query import process_query
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

query_bp = Blueprint("query", __name__)


@query_bp.route("/", methods=["POST"])
def natural_language_query():
    if not request.is_json:
        return api_response(message="JSON body required", status=400)

    question = request.json.get("question", "").strip()
    if not question:
        return api_response(message="Question is required", status=400)

    if len(question) > 500:
        return api_response(message="Question too long (max 500 chars)", status=400)

    try:
        result = process_query(question)
        engine = result.pop("engine", "rule_based")
        logger.info("NL Query: '%s' -> type=%s engine=%s", question[:80], result.get("type"), engine)
        return api_response(data={**result, "engine": engine})
    except Exception as e:
        logger.exception("Query processing failed: %s", question[:80])
        return api_response(message="Query processing failed", error=str(e), status=500)
