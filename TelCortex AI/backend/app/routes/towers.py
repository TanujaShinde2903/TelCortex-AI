import logging
from sqlalchemy import func
from flask import Blueprint
from app.extensions import db
from app.models.tower import Tower
from app.models.network_metric import NetworkMetric
from app.services.cdr_simulator import _ensure_towers
from app.utils.helpers import api_response

logger = logging.getLogger(__name__)

towers_bp = Blueprint("towers", __name__)


@towers_bp.route("/", methods=["GET"])
def list_towers():
    """Return all towers with their latest health metrics."""
    towers = Tower.query.all()
    if not towers:
        return api_response(data=[])

    latest_subq = (
        db.session.query(
            NetworkMetric.cell_tower_id,
            func.avg(NetworkMetric.avg_signal_strength).label("signal"),
            func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
            func.avg(NetworkMetric.avg_latency_ms).label("latency"),
            func.avg(NetworkMetric.active_connections).label("connections"),
            func.avg(NetworkMetric.data_throughput_mbps).label("throughput"),
            func.avg(NetworkMetric.call_success_rate).label("success_rate"),
            func.avg(NetworkMetric.avg_call_quality).label("quality"),
        )
        .group_by(NetworkMetric.cell_tower_id)
        .all()
    )
    metrics_map = {r.cell_tower_id: r for r in latest_subq}

    data = []
    for t in towers:
        m = metrics_map.get(t.tower_id)

        if m:
            signal = round(m.signal, 1)
            drop_rate = round(m.drop_rate * 100, 2)
            quality = round(m.quality, 2)
            latency = round(m.latency, 1)
            connections = int(m.connections)
            success_rate = round(m.success_rate * 100, 2)

            if signal < -95 or drop_rate > 10 or quality < 2.0:
                health = "critical"
            elif signal < -85 or drop_rate > 5 or quality < 3.0:
                health = "degraded"
            else:
                health = "active"
        else:
            signal = 0
            drop_rate = 0
            quality = 0
            latency = 0
            connections = 0
            success_rate = 0
            health = t.status

        data.append({
            **t.to_dict(),
            "signal": signal,
            "drop_rate": drop_rate,
            "quality": quality,
            "latency": latency,
            "active_connections": connections,
            "success_rate": success_rate,
            "health": health,
        })

    return api_response(data=data)


@towers_bp.route("/sync", methods=["POST"])
def sync_towers():
    """Upsert all towers from TOWER_GEO so stale coordinates are corrected."""
    try:
        summary = _ensure_towers()
        return api_response(
            data=summary,
            message=f"Towers synced: {summary['updated']} updated, {summary['created']} created",
        )
    except Exception as exc:
        logger.exception("Tower sync failed")
        return api_response(message=str(exc), status=500)
