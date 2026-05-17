from datetime import datetime
from app.extensions import db


class SubscriberProfile(db.Model):
    __tablename__ = "subscriber_profiles"

    id = db.Column(db.Integer, primary_key=True)
    subscriber_id = db.Column(db.String(30), nullable=False, unique=True, index=True)
    total_calls = db.Column(db.Integer, default=0)
    total_sms = db.Column(db.Integer, default=0)
    total_data_sessions = db.Column(db.Integer, default=0)
    avg_call_duration = db.Column(db.Float, default=0.0)
    avg_billing_amount = db.Column(db.Float, default=0.0)
    avg_quality_score = db.Column(db.Float, default=0.0)
    avg_signal_strength = db.Column(db.Float, default=0.0)
    frequent_towers = db.Column(db.JSON, default=list)
    international_call_ratio = db.Column(db.Float, default=0.0)
    dropped_call_ratio = db.Column(db.Float, default=0.0)
    last_seen = db.Column(db.DateTime, default=datetime.utcnow)
    risk_score_avg = db.Column(db.Float, default=0.0)
    anomaly_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # running-average helpers (not exposed via API, used internally)
    _total_records = db.Column(db.Integer, default=0)
    _intl_count = db.Column(db.Integer, default=0)
    _dropped_count = db.Column(db.Integer, default=0)
    _tower_counts = db.Column(db.JSON, default=dict)
    _risk_sum = db.Column(db.Float, default=0.0)
    _risk_count = db.Column(db.Integer, default=0)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "subscriber_id": self.subscriber_id,
            "total_calls": self.total_calls,
            "total_sms": self.total_sms,
            "total_data_sessions": self.total_data_sessions,
            "avg_call_duration": round(self.avg_call_duration, 1),
            "avg_billing_amount": round(self.avg_billing_amount, 2),
            "avg_quality_score": round(self.avg_quality_score, 2),
            "avg_signal_strength": round(self.avg_signal_strength, 1),
            "frequent_towers": self.frequent_towers or [],
            "international_call_ratio": round(self.international_call_ratio, 3),
            "dropped_call_ratio": round(self.dropped_call_ratio, 3),
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
            "risk_score_avg": round(self.risk_score_avg, 1),
            "anomaly_count": self.anomaly_count,
            "total_records": self._total_records,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def to_profile_dict(self):
        """Lightweight dict passed into agent analysis."""
        return {
            "subscriber_id": self.subscriber_id,
            "total_records": self._total_records,
            "total_calls": self.total_calls,
            "total_sms": self.total_sms,
            "total_data_sessions": self.total_data_sessions,
            "avg_call_duration": self.avg_call_duration,
            "avg_billing_amount": self.avg_billing_amount,
            "avg_quality_score": self.avg_quality_score,
            "avg_signal_strength": self.avg_signal_strength,
            "frequent_towers": self.frequent_towers or [],
            "international_call_ratio": self.international_call_ratio,
            "dropped_call_ratio": self.dropped_call_ratio,
            "risk_score_avg": self.risk_score_avg,
            "anomaly_count": self.anomaly_count,
        }
