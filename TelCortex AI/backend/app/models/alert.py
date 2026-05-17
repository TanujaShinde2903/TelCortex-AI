from datetime import datetime
from app.extensions import db


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    agent_type = db.Column(db.String(30), nullable=False, index=True)
    severity = db.Column(db.String(10), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    cdr_id = db.Column(db.Integer, db.ForeignKey("cdr_records.id"), nullable=True)
    metadata_json = db.Column(db.JSON, default=dict)
    is_resolved = db.Column(db.Boolean, default=False)
    resolved_at = db.Column(db.DateTime, nullable=True)
    batch_id = db.Column(db.String(36), nullable=True, index=True)
    correlation_id = db.Column(db.String(50), nullable=True, index=True)
    feedback = db.Column(db.String(20), nullable=True)
    feedback_by = db.Column(db.String(50), nullable=True)
    feedback_at = db.Column(db.DateTime, nullable=True)
    feedback_notes = db.Column(db.Text, nullable=True)
    auto_resolved = db.Column(db.Boolean, default=False)
    resolution_note = db.Column(db.Text, nullable=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "agent_type": self.agent_type,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "cdr_id": self.cdr_id,
            "metadata": self.metadata_json,
            "is_resolved": self.is_resolved,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "auto_resolved": self.auto_resolved or False,
            "resolution_note": self.resolution_note,
            "batch_id": self.batch_id,
            "correlation_id": self.correlation_id,
            "feedback": self.feedback,
            "feedback_by": self.feedback_by,
            "feedback_at": self.feedback_at.isoformat() if self.feedback_at else None,
            "feedback_notes": self.feedback_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
