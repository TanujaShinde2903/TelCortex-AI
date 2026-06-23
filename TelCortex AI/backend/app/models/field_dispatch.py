from datetime import datetime
from app.extensions import db


class FieldDispatch(db.Model):
    __tablename__ = "field_dispatches"

    id = db.Column(db.Integer, primary_key=True)
    action_id = db.Column(db.Integer, db.ForeignKey("actions.id"), nullable=True, index=True)
    technician_name = db.Column(db.String(100), nullable=False)
    technician_id = db.Column(db.String(30), nullable=False, index=True)
    tower_id = db.Column(db.String(20), nullable=True, index=True)
    dispatch_type = db.Column(db.String(30), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="dispatched", index=True)
    priority = db.Column(db.String(5), nullable=False, default="P3")
    estimated_arrival = db.Column(db.DateTime, nullable=True)
    actual_arrival = db.Column(db.DateTime, nullable=True)
    completion_notes = db.Column(db.Text, nullable=True)
    technician_email = db.Column(db.String(120), nullable=True)
    email_sent_at = db.Column(db.DateTime, nullable=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    action = db.relationship("Action", backref=db.backref("dispatches", lazy="dynamic"))

    def to_dict(self):
        return {
            "id": self.id,
            "action_id": self.action_id,
            "technician_name": self.technician_name,
            "technician_id": self.technician_id,
            "tower_id": self.tower_id,
            "dispatch_type": self.dispatch_type,
            "status": self.status,
            "priority": self.priority,
            "estimated_arrival": self.estimated_arrival.isoformat() if self.estimated_arrival else None,
            "actual_arrival": self.actual_arrival.isoformat() if self.actual_arrival else None,
            "completion_notes": self.completion_notes,
            "technician_email": self.technician_email,
            "email_sent_at": self.email_sent_at.isoformat() if self.email_sent_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
