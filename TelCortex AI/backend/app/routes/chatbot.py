import logging
from flask import Blueprint, request
from app.extensions import socketio
from app.services.customer_chatbot import send_message, get_history, escalate_to_agent
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

chatbot_bp = Blueprint("chatbot", __name__)


@chatbot_bp.route("/message", methods=["POST"])
def chat_message():
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    if not message:
        return api_response(message="Message is required", status=400)

    session_id = data.get("session_id", "")
    subscriber_id = data.get("subscriber_id")

    result = send_message(session_id, message, subscriber_id)

    socketio.emit("chat_message", {
        "type": "bot_response",
        "session_id": result["session_id"],
        "message": result["message"],
        "intent": result["intent"],
    })

    return api_response(data=result)


@chatbot_bp.route("/history/<session_id>", methods=["GET"])
def chat_history(session_id):
    history = get_history(session_id)
    return api_response(data={"session_id": session_id, "messages": history})


@chatbot_bp.route("/escalate", methods=["POST"])
def chat_escalate():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id", "")
    subscriber_id = data.get("subscriber_id")
    issue_summary = data.get("issue_summary", "")

    if not session_id:
        return api_response(message="session_id is required", status=400)

    result = escalate_to_agent(session_id, subscriber_id, issue_summary)

    socketio.emit("chat_escalated", {
        "type": "escalation",
        "session_id": session_id,
        "ticket_number": result["ticket_number"],
    })

    return api_response(data=result, message="Escalated to human agent")
