import logging
from collections import defaultdict
from sqlalchemy import func
from app.extensions import db
from app.models.alert import Alert
from app.models.cdr import CDRRecord

logger = logging.getLogger(__name__)

AGENT_TYPES = [
    "fraud_detection", "network_anomaly", "revenue_leakage",
    "qos_monitor", "churn_prediction",
]


def get_agent_accuracy(agent_type):
    """Calculate precision for a single agent: TP / (TP + FP)."""
    tp = Alert.query.filter_by(agent_type=agent_type, feedback="true_positive").count()
    fp = Alert.query.filter_by(agent_type=agent_type, feedback="false_positive").count()
    total_feedback = tp + fp
    total_alerts = Alert.query.filter_by(agent_type=agent_type).count()
    reviewed = Alert.query.filter(
        Alert.agent_type == agent_type,
        Alert.feedback.isnot(None),
    ).count()

    precision = (tp / total_feedback) if total_feedback > 0 else None

    return {
        "agent_type": agent_type,
        "true_positives": tp,
        "false_positives": fp,
        "total_reviewed": reviewed,
        "total_alerts": total_alerts,
        "precision": round(precision, 3) if precision is not None else None,
        "review_coverage": round(reviewed / total_alerts, 3) if total_alerts > 0 else 0,
    }


def get_accuracy_report():
    """Return accuracy metrics for all agents + overall stats."""
    agents = {}
    total_tp = 0
    total_fp = 0

    for agent in AGENT_TYPES:
        acc = get_agent_accuracy(agent)
        agents[agent] = acc
        total_tp += acc["true_positives"]
        total_fp += acc["false_positives"]

    total_feedback = total_tp + total_fp
    overall_precision = (total_tp / total_feedback) if total_feedback > 0 else None

    return {
        "agents": agents,
        "overall": {
            "true_positives": total_tp,
            "false_positives": total_fp,
            "total_reviewed": total_feedback,
            "precision": round(overall_precision, 3) if overall_precision is not None else None,
        },
    }


def get_false_positive_patterns(agent_type):
    """Analyze CDR characteristics that correlate with false positives for an agent."""
    fp_alerts = (
        Alert.query
        .filter_by(agent_type=agent_type, feedback="false_positive")
        .limit(200)
        .all()
    )

    if not fp_alerts:
        return {"agent_type": agent_type, "patterns": [], "count": 0}

    cdr_ids = [a.cdr_id for a in fp_alerts if a.cdr_id]
    if not cdr_ids:
        return {"agent_type": agent_type, "patterns": [], "count": len(fp_alerts)}

    cdrs = CDRRecord.query.filter(CDRRecord.id.in_(cdr_ids)).all()

    call_types = defaultdict(int)
    statuses = defaultdict(int)
    towers = defaultdict(int)
    intl_count = 0

    for cdr in cdrs:
        call_types[cdr.call_type or "unknown"] += 1
        statuses[cdr.status or "unknown"] += 1
        towers[cdr.cell_tower_id or "unknown"] += 1
        if getattr(cdr, "is_international", False):
            intl_count += 1

    patterns = []

    dominant_type = max(call_types, key=call_types.get) if call_types else None
    if dominant_type and call_types[dominant_type] > len(cdrs) * 0.5:
        patterns.append({
            "pattern": "call_type_bias",
            "detail": f"{call_types[dominant_type]}/{len(cdrs)} false positives are '{dominant_type}' calls",
            "value": dominant_type,
            "ratio": round(call_types[dominant_type] / len(cdrs), 2),
        })

    dominant_status = max(statuses, key=statuses.get) if statuses else None
    if dominant_status and statuses[dominant_status] > len(cdrs) * 0.5:
        patterns.append({
            "pattern": "status_bias",
            "detail": f"{statuses[dominant_status]}/{len(cdrs)} false positives have status '{dominant_status}'",
            "value": dominant_status,
            "ratio": round(statuses[dominant_status] / len(cdrs), 2),
        })

    top_tower = max(towers, key=towers.get) if towers else None
    if top_tower and towers[top_tower] > len(cdrs) * 0.3:
        patterns.append({
            "pattern": "tower_concentration",
            "detail": f"{towers[top_tower]}/{len(cdrs)} false positives come from tower '{top_tower}'",
            "value": top_tower,
            "ratio": round(towers[top_tower] / len(cdrs), 2),
        })

    if intl_count > len(cdrs) * 0.5:
        patterns.append({
            "pattern": "international_bias",
            "detail": f"{intl_count}/{len(cdrs)} false positives involve international calls",
            "ratio": round(intl_count / len(cdrs), 2),
        })

    return {
        "agent_type": agent_type,
        "count": len(fp_alerts),
        "patterns": patterns,
        "call_type_distribution": dict(call_types),
        "status_distribution": dict(statuses),
    }
