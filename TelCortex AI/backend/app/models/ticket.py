from datetime import datetime
from app.extensions import db


# SLA targets per priority (minutes): (MTTA target, MTTR target)
# Aligned to industry NOC standards
SLA_TARGETS = {
    "P1": (5, 120),     # Critical: 5 min ack, 2 h resolve
    "P2": (15, 240),    # High: 15 min ack, 4 h resolve
    "P3": (60, 480),    # Medium: 1 h ack, 8 h resolve
    "P4": (120, 1440),  # Low: 2 h ack, 24 h resolve
}


class Ticket(db.Model):
    __tablename__ = "tickets"

    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.Integer, db.ForeignKey("alerts.id"), nullable=False, index=True)
    ticket_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    assigned_team = db.Column(db.String(30), nullable=False, index=True)
    priority = db.Column(db.String(5), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="open", index=True)
    resolution_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)
    acknowledged_at = db.Column(db.DateTime, nullable=True)
    acknowledged_by = db.Column(db.String(50), nullable=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)

    alert = db.relationship("Alert", backref=db.backref("ticket", uselist=False, lazy=True))

    def _minutes_between(self, end: datetime | None) -> float | None:
        if not end or not self.created_at:
            return None
        return round((end - self.created_at).total_seconds() / 60.0, 1)

    @property
    def mtta_minutes(self) -> float | None:
        return self._minutes_between(self.acknowledged_at)

    @property
    def mttr_minutes(self) -> float | None:
        return self._minutes_between(self.resolved_at)

    @property
    def sla_status(self) -> str:
        """Returns 'on_track', 'at_risk', or 'breached'."""
        priority = (self.priority or "P3").upper()
        mtta_target, mttr_target = SLA_TARGETS.get(priority, (60, 480))
        now = datetime.utcnow()

        if self.resolved_at:
            mttr = (self.resolved_at - self.created_at).total_seconds() / 60.0
            return "breached" if mttr > mttr_target else "on_track"

        elapsed_minutes = (now - self.created_at).total_seconds() / 60.0 if self.created_at else 0
        relevant_target = mtta_target if not self.acknowledged_at else mttr_target

        if elapsed_minutes > relevant_target:
            return "breached"
        if elapsed_minutes > relevant_target * 0.75:
            return "at_risk"
        return "on_track"

    def to_dict(self):
        priority = (self.priority or "P3").upper()
        mtta_target, mttr_target = SLA_TARGETS.get(priority, (60, 480))
        return {
            "id": self.id,
            "alert_id": self.alert_id,
            "ticket_number": self.ticket_number,
            "title": self.title,
            "description": self.description,
            "assigned_team": self.assigned_team,
            "priority": self.priority,
            "status": self.status,
            "resolution_notes": self.resolution_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "acknowledged_at": self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            "acknowledged_by": self.acknowledged_by,
            "mtta_minutes": self.mtta_minutes,
            "mttr_minutes": self.mttr_minutes,
            "sla_status": self.sla_status,
            "sla_targets": {"mtta_minutes": mtta_target, "mttr_minutes": mttr_target},
        }
