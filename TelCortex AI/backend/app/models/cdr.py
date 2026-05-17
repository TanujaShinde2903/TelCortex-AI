from datetime import datetime
from app.extensions import db


class CDRRecord(db.Model):
    __tablename__ = "cdr_records"

    id = db.Column(db.Integer, primary_key=True)
    caller_number = db.Column(db.String(20), nullable=False, index=True)
    callee_number = db.Column(db.String(20), nullable=False, index=True)
    call_type = db.Column(db.String(10), nullable=False)  # voice, sms, data
    duration_seconds = db.Column(db.Integer, default=0)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=True)
    cell_tower_id = db.Column(db.String(20), nullable=False, index=True)
    signal_strength = db.Column(db.Float, default=0.0)
    call_quality_score = db.Column(db.Float, default=0.0)
    data_usage_mb = db.Column(db.Float, default=0.0)
    billing_amount = db.Column(db.Float, default=0.0)
    is_international = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(15), default="completed")  # completed, dropped, failed
    imsi = db.Column(db.String(20), nullable=True)
    imei = db.Column(db.String(20), nullable=True)
    batch_id = db.Column(db.String(36), nullable=True, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    agent_results = db.relationship("AgentResult", backref="cdr_record", lazy="dynamic")
    alerts = db.relationship("Alert", backref="cdr_record", lazy="dynamic")

    def to_dict(self):
        return {
            "id": self.id,
            "caller_number": self.caller_number,
            "callee_number": self.callee_number,
            "call_type": self.call_type,
            "duration_seconds": self.duration_seconds,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "cell_tower_id": self.cell_tower_id,
            "signal_strength": self.signal_strength,
            "call_quality_score": self.call_quality_score,
            "data_usage_mb": self.data_usage_mb,
            "billing_amount": self.billing_amount,
            "is_international": self.is_international,
            "status": self.status,
            "imsi": self.imsi,
            "imei": self.imei,
            "batch_id": self.batch_id,
            "operator_id": self.operator_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
