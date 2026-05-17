from datetime import datetime
from app.extensions import db


class Operator(db.Model):
    __tablename__ = "operators"

    id = db.Column(db.String(50), primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    country_code = db.Column(db.String(5), default="IN")
    currency = db.Column(db.String(10), default="INR")
    arpu_inr = db.Column(db.Float, default=0.0)
    fraud_threshold = db.Column(db.Float, default=50.0)
    churn_threshold = db.Column(db.Float, default=60.0)
    threshold_overrides = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "country_code": self.country_code,
            "currency": self.currency,
            "arpu_inr": self.arpu_inr,
            "fraud_threshold": self.fraud_threshold,
            "churn_threshold": self.churn_threshold,
            "threshold_overrides": self.threshold_overrides or {},
        }
