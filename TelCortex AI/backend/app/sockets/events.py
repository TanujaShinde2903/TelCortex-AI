import logging
import time
from flask_socketio import emit
from app.extensions import socketio

logger = logging.getLogger(__name__)

connected_clients = set()


@socketio.on("connect")
def handle_connect():
    client_id = f"client_{int(time.time() * 1000)}"
    connected_clients.add(client_id)
    logger.info("Client connected: %s (total: %d)", client_id, len(connected_clients))
    emit("connection_status", {
        "status": "connected",
        "client_id": client_id,
        "connected_clients": len(connected_clients),
        "timestamp": time.time(),
    })


@socketio.on("disconnect")
def handle_disconnect():
    if connected_clients:
        connected_clients.pop()
    logger.info("Client disconnected (total: %d)", len(connected_clients))


@socketio.on("ping_server")
def handle_ping(data):
    emit("pong_server", {
        "received": data,
        "server_time": time.time(),
        "connected_clients": len(connected_clients),
    })


@socketio.on("request_status")
def handle_status_request():
    from app.models.agent_result import AgentResult
    from app.models.alert import Alert
    from app.models.cdr import CDRRecord

    total_cdr = CDRRecord.query.count()
    total_results = AgentResult.query.filter_by(status="completed").count()
    active_alerts = Alert.query.filter_by(is_resolved=False).count()

    emit("system_status", {
        "total_records": total_cdr,
        "total_analyses": total_results,
        "active_alerts": active_alerts,
        "connected_clients": len(connected_clients),
        "timestamp": time.time(),
    })
