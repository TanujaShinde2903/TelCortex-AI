"""
retention_campaign - SQLAlchemy model for the email retention campaign pipeline.

Lifecycle:
    pending -> approved / rejected -> sent -> feedback
"""
from datetime import datetime
from app.extensions import db


class RetentionCampaign(db.Model):
    __tablename__ = "retention_campaigns"

    id = db.Column(db.Integer, primary_key=True)

    # Subscriber identity
    subscriber_id = db.Column(db.String(50), nullable=False, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    subscriber_email = db.Column(db.String(120), nullable=True)

    # Churn risk snapshot at campaign creation time
    churn_probability = db.Column(db.Float, nullable=False, default=0.0)
    risk_tier = db.Column(db.String(10), nullable=False, default="high")
    retention_action = db.Column(db.String(30), nullable=True)
    primary_reason = db.Column(db.String(200), nullable=True)

    # Strategy / offer
    strategy_title = db.Column(db.String(120), nullable=True)
    strategy_detail = db.Column(db.Text, nullable=True)
    offer_details = db.Column(db.JSON, nullable=True)

    # Generated email content
    email_subject = db.Column(db.String(200), nullable=True)
    email_body = db.Column(db.Text, nullable=True)

    # Approval workflow: pending | approved | rejected | sent
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    manager_notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    sent_at = db.Column(db.DateTime, nullable=True)

    # Feedback loop: no_response | offer_accepted | churned | retained
    feedback = db.Column(db.String(30), nullable=True)
    feedback_at = db.Column(db.DateTime, nullable=True)
    feedback_notes = db.Column(db.Text, nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "subscriber_id": self.subscriber_id,
            "operator_id": self.operator_id,
            "subscriber_email": self.subscriber_email,
            "churn_probability": round(self.churn_probability, 4),
            "risk_tier": self.risk_tier,
            "retention_action": self.retention_action,
            "primary_reason": self.primary_reason,
            "strategy_title": self.strategy_title,
            "strategy_detail": self.strategy_detail,
            "offer_details": self.offer_details or {},
            "email_subject": self.email_subject,
            "email_body": self.email_body,
            "status": self.status,
            "manager_notes": self.manager_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "feedback": self.feedback,
            "feedback_at": self.feedback_at.isoformat() if self.feedback_at else None,
            "feedback_notes": self.feedback_notes,
        }
