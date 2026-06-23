import logging
from flask import Blueprint, request
from sqlalchemy import func
from app.extensions import db
from app.models.agent_result import AgentResult
from app.utils.helpers import api_response, paginate_query
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

agents_bp = Blueprint("agents", __name__)

AGENT_TYPES = ["fraud_detection", "network_anomaly", "revenue_leakage", "qos_monitor", "churn_prediction", "customer_experience"]
AGENT_LABELS = {
    "fraud_detection": "Fraud Detection",
    "network_anomaly": "Network Anomaly",
    "revenue_leakage": "Revenue Leakage",
    "qos_monitor": "QoS Monitor",
    "churn_prediction": "Churn Prediction",
    "customer_experience": "Customer Experience",
}


@agents_bp.route("/status", methods=["GET"])
def agent_status():
    oid = get_operator_id()
    statuses = {}
    for agent_type in AGENT_TYPES:
        base = AgentResult.query.filter_by(agent_type=agent_type)
        if oid:
            base = base.filter_by(operator_id=oid)
        total = base.count()
        completed = base.filter_by(status="completed").count()
        errors = base.filter_by(status="error").count()
        processing = base.filter_by(status="processing").count()

        agg_q = db.session.query(
            func.avg(AgentResult.risk_score),
            func.avg(AgentResult.processing_time_ms),
            func.max(AgentResult.risk_score),
            func.avg(AgentResult.llm_latency_ms),
            func.avg(AgentResult.rule_latency_ms),
        ).filter(AgentResult.agent_type == agent_type, AgentResult.status == "completed")
        if oid:
            agg_q = agg_q.filter(AgentResult.operator_id == oid)
        avg_risk, avg_time, max_risk, avg_llm_ms, avg_rule_ms = agg_q.one()
        avg_risk = avg_risk or 0
        avg_time = avg_time or 0
        max_risk = max_risk or 0

        # Engine breakdown counts
        engine_q = db.session.query(
            AgentResult.engine, func.count(AgentResult.id)
        ).filter(AgentResult.agent_type == agent_type, AgentResult.status == "completed")
        if oid:
            engine_q = engine_q.filter(AgentResult.operator_id == oid)
        engine_counts = {row[0]: row[1] for row in engine_q.group_by(AgentResult.engine).all()}

        statuses[agent_type] = {
            "label": AGENT_LABELS[agent_type],
            "total_processed": total,
            "completed": completed,
            "errors": errors,
            "processing": processing,
            "avg_risk_score": round(avg_risk, 1),
            "max_risk_score": round(max_risk, 1),
            "avg_processing_ms": round(avg_time),
            "status": "processing" if processing > 0 else ("healthy" if errors == 0 else "degraded"),
            "engine_breakdown": {
                "llm": engine_counts.get("llm", 0),
                "rule_based_fallback": engine_counts.get("rule_based_fallback", 0),
                "rule_based": engine_counts.get("rule_based", 0),
            },
            "avg_llm_latency_ms": round(avg_llm_ms or 0),
            "avg_rule_latency_ms": round(avg_rule_ms or 0),
        }

    return api_response(data=statuses)


@agents_bp.route("/results", methods=["GET"])
def list_results():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    agent_type = request.args.get("agent_type")
    min_risk = request.args.get("min_risk", type=float)
    batch_id = request.args.get("batch_id")

    oid = get_operator_id()
    query = AgentResult.query.order_by(AgentResult.created_at.desc())

    if oid:
        query = query.filter_by(operator_id=oid)
    if agent_type and agent_type in AGENT_TYPES:
        query = query.filter_by(agent_type=agent_type)
    if min_risk is not None:
        query = query.filter(AgentResult.risk_score >= min_risk)
    if batch_id:
        query = query.filter_by(batch_id=batch_id)

    result = paginate_query(query, page, per_page)
    return api_response(data=result)


@agents_bp.route("/results/<int:result_id>", methods=["GET"])
def get_result(result_id):
    result = db.session.get(AgentResult, result_id)
    if not result:
        return api_response(message="Result not found", status=404)
    return api_response(data=result.to_dict())


@agents_bp.route("/accuracy", methods=["GET"])
def accuracy_report():
    from app.services.feedback_service import get_accuracy_report, get_false_positive_patterns
    report = get_accuracy_report()

    agent_type = request.args.get("agent_type")
    if agent_type and agent_type in AGENT_TYPES:
        report["false_positive_patterns"] = get_false_positive_patterns(agent_type)

    return api_response(data=report)


@agents_bp.route("/risk-distribution", methods=["GET"])
def risk_distribution():
    oid = get_operator_id()
    distribution = {}
    for agent_type in AGENT_TYPES:
        base = AgentResult.query.filter_by(agent_type=agent_type, status="completed")
        if oid:
            base = base.filter_by(operator_id=oid)
        low = base.filter(AgentResult.risk_score < 25).count()
        medium = base.filter(AgentResult.risk_score.between(25, 49.9)).count()
        high = base.filter(AgentResult.risk_score.between(50, 74.9)).count()
        critical = base.filter(AgentResult.risk_score >= 75).count()

        distribution[agent_type] = {
            "low": low,
            "medium": medium,
            "high": high,
            "critical": critical,
        }

    return api_response(data=distribution)
