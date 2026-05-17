import logging
from app.extensions import db
from app.models.operator import Operator

logger = logging.getLogger(__name__)

DEMO_OPERATORS = [
    {
        "id": "airtel_india",
        "name": "Airtel India",
        "country_code": "IN",
        "currency": "INR",
        "arpu_inr": 280.0,
        "fraud_threshold": 55.0,
        "churn_threshold": 60.0,
        "threshold_overrides": {
            "fraud_detection": {
                "DURATION_ANOMALY_THRESHOLD": 6000,
            },
            "churn_prediction": {
                "QUALITY_DROP_THRESHOLD": 0.8,
            },
        },
    },
    {
        "id": "jio_india",
        "name": "Jio India",
        "country_code": "IN",
        "currency": "INR",
        "arpu_inr": 180.0,
        "fraud_threshold": 45.0,
        "churn_threshold": 55.0,
        "threshold_overrides": {
            "fraud_detection": {
                "LOW_BILLING_RATIO_THRESHOLD": 0.003,
                "RAPID_CALL_DURATION_THRESHOLD": 10,
            },
            "revenue_leakage": {
                "VOICE_RATE_PER_SEC": 0.010,
                "DATA_RATE_PER_MB": 0.005,
            },
        },
    },
    {
        "id": "bsnl_india",
        "name": "BSNL India",
        "country_code": "IN",
        "currency": "INR",
        "arpu_inr": 120.0,
        "fraud_threshold": 65.0,
        "churn_threshold": 70.0,
        "threshold_overrides": {
            "qos_monitor": {
                "SLA_QUALITY_TARGET": 3.0,
                "SLA_DROP_RATE_MAX": 0.07,
            },
            "network_anomaly": {
                "SIGNAL_CRITICAL": -105,
                "SIGNAL_WARNING": -95,
            },
        },
    },
]


def seed_operators() -> None:
    """Insert demo operators if they don't already exist."""
    existing_ids = {op.id for op in Operator.query.all()}
    created = 0
    for data in DEMO_OPERATORS:
        if data["id"] not in existing_ids:
            op = Operator(**data)
            db.session.add(op)
            created += 1
    if created:
        db.session.commit()
        logger.info("Seeded %d demo operators", created)


def get_operator(operator_id: str) -> Operator | None:
    return db.session.get(Operator, operator_id)
