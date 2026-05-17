from datetime import datetime
from app.extensions import db


class SIMCard(db.Model):
    __tablename__ = "sim_cards"

    id = db.Column(db.Integer, primary_key=True)
    iccid = db.Column(db.String(22), unique=True, nullable=False, index=True)
    imsi = db.Column(db.String(20), nullable=True, index=True)
    msisdn = db.Column(db.String(20), nullable=True, index=True)
    sim_type = db.Column(db.String(10), nullable=False, default="physical")
    status = db.Column(db.String(15), nullable=False, default="inactive", index=True)
    subscriber_id = db.Column(db.String(30), nullable=True, index=True)
    activated_at = db.Column(db.DateTime, nullable=True)
    suspended_at = db.Column(db.DateTime, nullable=True)
    blocked_at = db.Column(db.DateTime, nullable=True)
    blocked_reason = db.Column(db.String(200), nullable=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "iccid": self.iccid,
            "imsi": self.imsi,
            "msisdn": self.msisdn,
            "sim_type": self.sim_type,
            "status": self.status,
            "subscriber_id": self.subscriber_id,
            "activated_at": self.activated_at.isoformat() if self.activated_at else None,
            "suspended_at": self.suspended_at.isoformat() if self.suspended_at else None,
            "blocked_at": self.blocked_at.isoformat() if self.blocked_at else None,
            "blocked_reason": self.blocked_reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
