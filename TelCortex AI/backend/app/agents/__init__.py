from app.agents.fraud_detection import FraudDetectionAgent
from app.agents.network_anomaly import NetworkAnomalyAgent
from app.agents.revenue_leakage import RevenueLeakageAgent
from app.agents.qos_monitor import QoSMonitorAgent
from app.agents.churn_prediction import ChurnPredictionAgent

AGENT_REGISTRY = {
    "fraud_detection": FraudDetectionAgent,
    "network_anomaly": NetworkAnomalyAgent,
    "revenue_leakage": RevenueLeakageAgent,
    "qos_monitor": QoSMonitorAgent,
    "churn_prediction": ChurnPredictionAgent,
}

__all__ = [
    "FraudDetectionAgent",
    "NetworkAnomalyAgent",
    "RevenueLeakageAgent",
    "QoSMonitorAgent",
    "ChurnPredictionAgent",
    "AGENT_REGISTRY",
]
