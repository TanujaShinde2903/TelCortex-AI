from datetime import datetime
from app.extensions import db


class Action(db.Model):
    __tablename__ = "actions"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("alerts.id"), nullable=False, index=True)
    action_type = db.Column(db.String(30), nullable=False, index=True)
    status = db.Column(db.String(20), default="pending_approval", index=True)
    auto_approved = db.Column(db.Boolean, default=False)
    details = db.Column(db.JSON, default=dict)
    approved_by = db.Column(db.String(50), nullable=True)
    executed_at = db.Column(db.DateTime, nullable=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    alert = db.relationship("Alert", backref=db.backref("actions", lazy="dynamic"))

    def to_dict(self):
        return {
            "id": self.id,
            "alert_id": self.alert_id,
            "action_type": self.action_type,
            "status": self.status,
            "auto_approved": self.auto_approved,
            "details": self.details,
            "approved_by": self.approved_by,
            "executed_at": self.executed_at.isoformat() if self.executed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
