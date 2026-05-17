from datetime import datetime
from app.extensions import db


class NetworkMetric(db.Model):
    __tablename__ = "network_metrics"

    id = db.Column(db.Integer, primary_key=True)
    cell_tower_id = db.Column(db.String(20), nullable=False, index=True)
    timestamp = db.Column(db.DateTime, nullable=False, index=True)
    avg_signal_strength = db.Column(db.Float, default=0.0)
    dropped_call_rate = db.Column(db.Float, default=0.0)
    avg_latency_ms = db.Column(db.Float, default=0.0)
    active_connections = db.Column(db.Integer, default=0)
    data_throughput_mbps = db.Column(db.Float, default=0.0)
    call_success_rate = db.Column(db.Float, default=0.0)
    avg_call_quality = db.Column(db.Float, default=0.0)
    batch_id = db.Column(db.String(36), nullable=True, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "cell_tower_id": self.cell_tower_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "avg_signal_strength": self.avg_signal_strength,
            "dropped_call_rate": self.dropped_call_rate,
            "avg_latency_ms": self.avg_latency_ms,
            "active_connections": self.active_connections,
            "data_throughput_mbps": self.data_throughput_mbps,
            "call_success_rate": self.call_success_rate,
            "avg_call_quality": self.avg_call_quality,
            "batch_id": self.batch_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
