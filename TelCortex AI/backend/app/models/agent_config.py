from datetime import datetime
from app.extensions import db


class AgentConfig(db.Model):
    __tablename__ = "agent_configs"

    id = db.Column(db.Integer, primary_key=True)
    agent_type = db.Column(db.String(50), unique=True, nullable=False, index=True)
    thresholds = db.Column(db.JSON, default=dict)
    is_enabled = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column(db.String(50), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "agent_type": self.agent_type,
            "thresholds": self.thresholds or {},
            "is_enabled": self.is_enabled,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "updated_by": self.updated_by,
        }
