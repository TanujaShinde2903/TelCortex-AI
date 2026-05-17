import logging
from datetime import datetime, timedelta
from flask import current_app
from sqlalchemy import func
from app.extensions import db
from app.models.cdr import CDRRecord
from app.models.agent_result import AgentResult
from app.models.alert import Alert
from app.models.network_metric import NetworkMetric

logger = logging.getLogger(__name__)


def cleanup_old_data() -> dict:
    """Delete records older than configured retention periods."""
    now = datetime.utcnow()
    cdr_days = current_app.config.get("CDR_RETENTION_DAYS", 90)
    alert_days = current_app.config.get("ALERT_RETENTION_DAYS", 180)
    metric_days = current_app.config.get("METRIC_RETENTION_DAYS", 365)

    cdr_cutoff = now - timedelta(days=cdr_days)
    alert_cutoff = now - timedelta(days=alert_days)
    metric_cutoff = now - timedelta(days=metric_days)

    old_cdr_ids = [
        r.id for r in
        CDRRecord.query.filter(CDRRecord.created_at < cdr_cutoff)
        .with_entities(CDRRecord.id).all()
    ]

    results_deleted = 0
    if old_cdr_ids:
        results_deleted = AgentResult.query.filter(
            AgentResult.cdr_id.in_(old_cdr_ids)
        ).delete(synchronize_session=False)

    cdrs_deleted = 0
    if old_cdr_ids:
        cdrs_deleted = CDRRecord.query.filter(
            CDRRecord.id.in_(old_cdr_ids)
        ).delete(synchronize_session=False)

    alerts_deleted = Alert.query.filter(
        Alert.is_resolved == True,  # noqa: E712
        Alert.created_at < alert_cutoff,
    ).delete(synchronize_session=False)

    metrics_deleted = NetworkMetric.query.filter(
        NetworkMetric.created_at < metric_cutoff,
    ).delete(synchronize_session=False)

    db.session.commit()

    summary = {
        "cdr_records_deleted": cdrs_deleted,
        "agent_results_deleted": results_deleted,
        "alerts_deleted": alerts_deleted,
        "metrics_deleted": metrics_deleted,
        "total_deleted": cdrs_deleted + results_deleted + alerts_deleted + metrics_deleted,
        "cutoffs": {
            "cdr": cdr_cutoff.isoformat(),
            "alert": alert_cutoff.isoformat(),
            "metric": metric_cutoff.isoformat(),
        },
    }
    logger.info("Retention cleanup: %s", summary)
    return summary


def get_retention_stats() -> dict:
    """Show record counts, oldest dates, and estimated cleanup counts."""
    now = datetime.utcnow()
    cdr_days = current_app.config.get("CDR_RETENTION_DAYS", 90)
    alert_days = current_app.config.get("ALERT_RETENTION_DAYS", 180)
    metric_days = current_app.config.get("METRIC_RETENTION_DAYS", 365)

    cdr_cutoff = now - timedelta(days=cdr_days)
    alert_cutoff = now - timedelta(days=alert_days)
    metric_cutoff = now - timedelta(days=metric_days)

    cdr_total = CDRRecord.query.count()
    cdr_oldest = db.session.query(func.min(CDRRecord.created_at)).scalar()
    cdr_expiring = CDRRecord.query.filter(CDRRecord.created_at < cdr_cutoff).count()

    result_total = AgentResult.query.count()

    alert_total = Alert.query.count()
    alert_resolved = Alert.query.filter_by(is_resolved=True).count()
    alert_oldest = db.session.query(func.min(Alert.created_at)).scalar()
    alert_expiring = Alert.query.filter(
        Alert.is_resolved == True,  # noqa: E712
        Alert.created_at < alert_cutoff,
    ).count()

    metric_total = NetworkMetric.query.count()
    metric_oldest = db.session.query(func.min(NetworkMetric.created_at)).scalar()
    metric_expiring = NetworkMetric.query.filter(
        NetworkMetric.created_at < metric_cutoff,
    ).count()

    return {
        "retention_policy": {
            "cdr_days": cdr_days,
            "alert_days": alert_days,
            "metric_days": metric_days,
        },
        "tables": {
            "cdr_records": {
                "total": cdr_total,
                "oldest": cdr_oldest.isoformat() if cdr_oldest else None,
                "expiring": cdr_expiring,
            },
            "agent_results": {
                "total": result_total,
            },
            "alerts": {
                "total": alert_total,
                "resolved": alert_resolved,
                "oldest": alert_oldest.isoformat() if alert_oldest else None,
                "expiring": alert_expiring,
            },
            "network_metrics": {
                "total": metric_total,
                "oldest": metric_oldest.isoformat() if metric_oldest else None,
                "expiring": metric_expiring,
            },
        },
        "estimated_cleanup": cdr_expiring + alert_expiring + metric_expiring,
    }
