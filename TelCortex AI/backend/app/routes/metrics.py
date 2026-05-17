import logging
from datetime import datetime, timedelta
from flask import Blueprint, request
from sqlalchemy import func
from app.extensions import db
from app.models.network_metric import NetworkMetric
from app.models.cdr import CDRRecord
from app.models.agent_result import AgentResult
from app.models.alert import Alert
from app.utils.helpers import api_response
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

metrics_bp = Blueprint("metrics", __name__)


@metrics_bp.route("/network", methods=["GET"])
def network_metrics():
    tower_id = request.args.get("tower_id")
    limit = request.args.get("limit", 120, type=int)
    oid = get_operator_id()

    query = NetworkMetric.query.order_by(NetworkMetric.timestamp.desc())

    if oid:
        query = query.filter_by(operator_id=oid)
    if tower_id:
        query = query.filter_by(cell_tower_id=tower_id)

    results = query.limit(min(500, limit)).all()
    results.reverse()

    return api_response(data=[m.to_dict() for m in results])


@metrics_bp.route("/towers", methods=["GET"])
def tower_overview():
    towers = (
        db.session.query(
            NetworkMetric.cell_tower_id,
            func.avg(NetworkMetric.avg_signal_strength).label("signal"),
            func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
            func.avg(NetworkMetric.avg_latency_ms).label("latency"),
            func.avg(NetworkMetric.active_connections).label("connections"),
            func.avg(NetworkMetric.data_throughput_mbps).label("throughput"),
            func.avg(NetworkMetric.call_success_rate).label("success_rate"),
            func.avg(NetworkMetric.avg_call_quality).label("quality"),
        )
        .group_by(NetworkMetric.cell_tower_id)
        .all()
    )

    data = []
    for t in towers:
        health = "healthy"
        if t.signal < -95 or t.drop_rate > 0.10 or t.quality < 2.0:
            health = "critical"
        elif t.signal < -85 or t.drop_rate > 0.06 or t.quality < 3.0:
            health = "warning"

        data.append({
            "tower_id": t.cell_tower_id,
            "avg_signal": round(t.signal, 1),
            "drop_rate": round(t.drop_rate * 100, 2),
            "avg_latency_ms": round(t.latency, 1),
            "active_connections": int(t.connections),
            "throughput_mbps": round(t.throughput, 1),
            "success_rate": round(t.success_rate * 100, 2),
            "avg_quality": round(t.quality, 2),
            "health": health,
        })

    data.sort(key=lambda x: x["avg_signal"])
    return api_response(data=data)


@metrics_bp.route("/dashboard", methods=["GET"])
def dashboard_metrics():
    oid = get_operator_id()
    cdr_q = CDRRecord.query
    ar_q_base = AgentResult.query.filter_by(status="completed")
    alert_q = Alert.query
    if oid:
        cdr_q = cdr_q.filter_by(operator_id=oid)
        ar_q_base = ar_q_base.filter_by(operator_id=oid)
        alert_q = alert_q.filter_by(operator_id=oid)

    total_cdr = cdr_q.count()
    total_analyses = ar_q_base.count()
    avg_risk_q = db.session.query(func.avg(AgentResult.risk_score)).filter(AgentResult.status == "completed")
    avg_qual_q = db.session.query(func.avg(CDRRecord.call_quality_score))
    if oid:
        avg_risk_q = avg_risk_q.filter(AgentResult.operator_id == oid)
        avg_qual_q = avg_qual_q.filter(CDRRecord.operator_id == oid)
    avg_risk = avg_risk_q.scalar() or 0
    avg_quality = avg_qual_q.scalar() or 0

    active_alerts = alert_q.filter_by(is_resolved=False).count()
    critical_alerts = alert_q.filter_by(severity="critical", is_resolved=False).count()

    dropped = cdr_q.filter_by(status="dropped").count()
    failed = cdr_q.filter_by(status="failed").count()
    drop_rate = ((dropped + failed) / total_cdr * 100) if total_cdr else 0

    risk_breakdown = {}
    for agent_type in ["fraud_detection", "network_anomaly", "revenue_leakage", "qos_monitor"]:
        ar_q = db.session.query(func.avg(AgentResult.risk_score)).filter(
            AgentResult.agent_type == agent_type, AgentResult.status == "completed"
        )
        if oid:
            ar_q = ar_q.filter(AgentResult.operator_id == oid)
        avg = ar_q.scalar() or 0
        risk_breakdown[agent_type] = round(avg, 1)

    return api_response(data={
        "total_records": total_cdr,
        "total_analyses": total_analyses,
        "avg_risk_score": round(avg_risk, 1),
        "avg_quality_score": round(avg_quality, 2),
        "active_alerts": active_alerts,
        "critical_alerts": critical_alerts,
        "drop_rate": round(drop_rate, 2),
        "risk_by_agent": risk_breakdown,
    })


@metrics_bp.route("/risk-trends", methods=["GET"])
def risk_trends():
    """Average risk score per agent per 10-minute window for the last 24 hours."""
    hours = request.args.get("hours", 24, type=int)
    cutoff = datetime.utcnow() - timedelta(hours=min(hours, 168))
    oid = get_operator_id()

    agents = ["fraud_detection", "network_anomaly", "revenue_leakage", "qos_monitor", "churn_prediction"]

    trend_q = db.session.query(
        AgentResult.agent_type,
        AgentResult.created_at,
        AgentResult.risk_score,
    ).filter(
        AgentResult.status == "completed",
        AgentResult.agent_type.in_(agents),
        AgentResult.created_at >= cutoff,
    )
    if oid:
        trend_q = trend_q.filter(AgentResult.operator_id == oid)
    results = trend_q.order_by(AgentResult.created_at).all()

    from collections import defaultdict
    buckets = defaultdict(lambda: defaultdict(list))
    for agent_type, created_at, risk in results:
        ts = created_at or datetime.utcnow()
        window = ts.replace(minute=(ts.minute // 10) * 10, second=0, microsecond=0)
        buckets[window.isoformat()][agent_type].append(risk or 0)

    data = []
    for ts_key in sorted(buckets.keys()):
        entry = {"timestamp": ts_key}
        for agent in agents:
            scores = buckets[ts_key].get(agent, [])
            entry[agent] = round(sum(scores) / len(scores), 1) if scores else None
        data.append(entry)

    anomaly_points = (
        Alert.query
        .filter(
            Alert.agent_type == "timeseries_analyzer",
            Alert.created_at >= cutoff,
        )
        .order_by(Alert.created_at)
        .all()
    )

    anomalies = []
    for a in anomaly_points:
        meta = a.metadata_json or {}
        anomalies.append({
            "timestamp": a.created_at.isoformat() if a.created_at else None,
            "severity": a.severity,
            "title": a.title,
            "trend_type": meta.get("trend_type", "unknown"),
        })

    return api_response(data={"trends": data, "anomalies": anomalies})


@metrics_bp.route("/dashboard/trend", methods=["GET"])
def dashboard_trend():
    """Compare current period vs previous period for KPI trend indicators."""
    hours = request.args.get("hours", 24, type=int)
    now = datetime.utcnow()
    current_start = now - timedelta(hours=hours)
    previous_start = current_start - timedelta(hours=hours)

    def period_stats(start, end):
        cdr_count = CDRRecord.query.filter(
            CDRRecord.created_at >= start, CDRRecord.created_at < end
        ).count()
        avg_risk = db.session.query(func.avg(AgentResult.risk_score)).filter(
            AgentResult.status == "completed",
            AgentResult.created_at >= start,
            AgentResult.created_at < end,
        ).scalar() or 0
        avg_quality = db.session.query(func.avg(CDRRecord.call_quality_score)).filter(
            CDRRecord.created_at >= start, CDRRecord.created_at < end
        ).scalar() or 0
        alert_count = Alert.query.filter(
            Alert.created_at >= start, Alert.created_at < end
        ).count()
        return {
            "records": cdr_count,
            "avg_risk": round(float(avg_risk), 1),
            "avg_quality": round(float(avg_quality), 2),
            "alerts": alert_count,
        }

    current = period_stats(current_start, now)
    previous = period_stats(previous_start, current_start)

    def pct_change(curr, prev):
        if prev == 0:
            return 100.0 if curr > 0 else 0.0
        return round((curr - prev) / prev * 100, 1)

    # Sparkline data: last 12 data points for mini charts
    bucket_hours = max(1, hours // 12)
    sparkline_records = []
    sparkline_risk = []
    sparkline_quality = []
    sparkline_alerts = []
    for i in range(12):
        bucket_end = now - timedelta(hours=bucket_hours * i)
        bucket_start = bucket_end - timedelta(hours=bucket_hours)
        r_count = CDRRecord.query.filter(
            CDRRecord.created_at >= bucket_start, CDRRecord.created_at < bucket_end
        ).count()
        r_risk = db.session.query(func.avg(AgentResult.risk_score)).filter(
            AgentResult.status == "completed",
            AgentResult.created_at >= bucket_start, AgentResult.created_at < bucket_end,
        ).scalar() or 0
        r_quality = db.session.query(func.avg(CDRRecord.call_quality_score)).filter(
            CDRRecord.created_at >= bucket_start, CDRRecord.created_at < bucket_end
        ).scalar() or 0
        r_alerts = Alert.query.filter(
            Alert.created_at >= bucket_start, Alert.created_at < bucket_end
        ).count()
        sparkline_records.append(r_count)
        sparkline_risk.append(round(float(r_risk), 1))
        sparkline_quality.append(round(float(r_quality), 2))
        sparkline_alerts.append(r_alerts)

    sparkline_records.reverse()
    sparkline_risk.reverse()
    sparkline_quality.reverse()
    sparkline_alerts.reverse()

    return api_response(data={
        "current": current,
        "previous": previous,
        "changes": {
            "total_records_change_pct": pct_change(current["records"], previous["records"]),
            "risk_score_change": round(current["avg_risk"] - previous["avg_risk"], 1),
            "quality_change": round(current["avg_quality"] - previous["avg_quality"], 2),
            "alert_count_change": current["alerts"] - previous["alerts"],
        },
        "sparklines": {
            "records": sparkline_records,
            "risk": sparkline_risk,
            "quality": sparkline_quality,
            "alerts": sparkline_alerts,
        },
    })


@metrics_bp.route("/telecom-kpis", methods=["GET"])
def telecom_kpis():
    """Industry-standard telecom KPIs: CSSR, TCH Drop Rate, MOS, Availability."""
    from app.services.kpi_service import compute_telecom_kpis
    hours = request.args.get("hours", 1, type=int)
    return api_response(data=compute_telecom_kpis(hours=hours))


@metrics_bp.route("/noc-scorecard", methods=["GET"])
def noc_scorecard():
    """Single endpoint that returns all data needed for the NOC scorecard page."""
    from app.services.kpi_service import compute_telecom_kpis
    from app.models.ticket import Ticket
    from app.models.action import Action

    hours = request.args.get("hours", 24, type=int)
    cutoff = datetime.utcnow() - timedelta(hours=hours)

    # 1. Network Health (telecom KPIs)
    network_health = compute_telecom_kpis(hours=hours)

    # 2. Incident Response (MTTA/MTTR)
    tickets_in_window = Ticket.query.filter(Ticket.created_at >= cutoff).all()
    mttas, mttrs, breaches = [], [], 0
    open_by_priority = {"P1": 0, "P2": 0, "P3": 0, "P4": 0}
    sla_targets = {"P1": (5, 120), "P2": (15, 240), "P3": (60, 480), "P4": (120, 1440)}

    for t in tickets_in_window:
        priority = (t.priority or "P3").upper()
        if t.status not in ("resolved", "closed"):
            open_by_priority[priority] = open_by_priority.get(priority, 0) + 1

        ack_at = getattr(t, "acknowledged_at", None)
        if ack_at and t.created_at:
            mtta = (ack_at - t.created_at).total_seconds() / 60.0
            mttas.append(mtta)
            target_mtta, _ = sla_targets.get(priority, (60, 480))
            if mtta > target_mtta:
                breaches += 1

        if t.resolved_at and t.created_at:
            mttr = (t.resolved_at - t.created_at).total_seconds() / 60.0
            mttrs.append(mttr)
            _, target_mttr = sla_targets.get(priority, (60, 480))
            if mttr > target_mttr:
                breaches += 1

    unacknowledged = sum(
        1 for t in tickets_in_window
        if not getattr(t, "acknowledged_at", None) and t.status not in ("resolved", "closed")
    )
    incident_response = {
        "avg_mtta_minutes": round(sum(mttas) / len(mttas), 2) if mttas else None,
        "avg_mttr_minutes": round(sum(mttrs) / len(mttrs), 2) if mttrs else None,
        "open_by_priority": open_by_priority,
        "sla_breaches": breaches,
        "total_tickets": len(tickets_in_window),
        "unacknowledged_tickets": unacknowledged,
    }

    # 3. Fraud Stopped (fraud alerts + revenue protected estimate)
    fraud_alerts = Alert.query.filter(
        Alert.agent_type == "fraud_detection",
        Alert.created_at >= cutoff,
    ).all()
    # Count all block_sim actions (pending, approved, or executed) — not just executed,
    # since auto-approval requires high confidence and demo SIMs may not always resolve.
    sims_blocked = Action.query.filter(
        Action.action_type == "block_sim",
        Action.created_at >= cutoff,
    ).count()
    # Compute fraud revenue protected: use estimated_loss from metadata when available,
    # fall back to the CDR's billing_amount for alerts where the agent didn't emit a loss figure.
    fraud_cdr_fallback_ids = [
        a.cdr_id for a in fraud_alerts
        if a.cdr_id and not (a.metadata_json or {}).get("estimated_loss")
    ]
    cdr_billing_map: dict = {}
    if fraud_cdr_fallback_ids:
        cdr_billing_map = dict(
            db.session.query(CDRRecord.id, CDRRecord.billing_amount)
            .filter(CDRRecord.id.in_(fraud_cdr_fallback_ids))
            .all()
        )
    fraud_revenue_protected = 0.0
    for a in fraud_alerts:
        meta = a.metadata_json or {}
        est_loss = meta.get("estimated_loss") or 0
        if not est_loss and a.cdr_id:
            est_loss = cdr_billing_map.get(a.cdr_id) or 0
        try:
            fraud_revenue_protected += float(est_loss) * 10  # 10x multiplier: blocks future losses
        except (TypeError, ValueError):
            pass
    fraud_stopped = {
        "fraud_alerts": len(fraud_alerts),
        "sims_blocked": sims_blocked,
        "revenue_protected_inr": round(fraud_revenue_protected, 0),
    }

    # 4. Revenue Assurance
    revenue_alerts = Alert.query.filter(
        Alert.agent_type == "revenue_leakage",
        Alert.created_at >= cutoff,
    ).all()
    billing_holds = Action.query.filter(
        Action.action_type == "hold_billing",
        Action.status == "executed",
        Action.created_at >= cutoff,
    ).count()
    revenue_at_risk = 0.0
    for a in revenue_alerts:
        meta = a.metadata_json or {}
        est = meta.get("estimated_loss") or 0
        try:
            revenue_at_risk += float(est)
        except (TypeError, ValueError):
            pass
    revenue_assurance = {
        "revenue_alerts": len(revenue_alerts),
        "billing_holds": billing_holds,
        "revenue_at_risk_inr": round(revenue_at_risk, 0),
    }

    # 5. AI Performance
    cdrs_analyzed = CDRRecord.query.filter(CDRRecord.created_at >= cutoff).count()
    auto_resolved = Alert.query.filter(
        Alert.auto_resolved == True,  # noqa: E712
        Alert.resolved_at >= cutoff,
    ).count()
    total_resolved = Alert.query.filter(
        Alert.is_resolved == True,  # noqa: E712
        Alert.resolved_at >= cutoff,
    ).count()
    auto_resolved_pct = (auto_resolved / total_resolved * 100) if total_resolved > 0 else 0.0
    true_positives = Alert.query.filter(
        Alert.feedback == "true_positive",
        Alert.created_at >= cutoff,
    ).count()
    false_positives = Alert.query.filter(
        Alert.feedback == "false_positive",
        Alert.created_at >= cutoff,
    ).count()
    precision = (true_positives / (true_positives + false_positives) * 100) if (true_positives + false_positives) > 0 else None

    ai_performance = {
        "cdrs_analyzed": cdrs_analyzed,
        "auto_resolved": auto_resolved,
        "auto_resolved_pct": round(auto_resolved_pct, 1),
        "agent_precision_pct": round(precision, 1) if precision is not None else None,
        "total_resolved": total_resolved,
    }

    return api_response(data={
        "hours": hours,
        "computed_at": datetime.utcnow().isoformat() + "Z",
        "network_health": network_health,
        "incident_response": incident_response,
        "fraud_stopped": fraud_stopped,
        "revenue_assurance": revenue_assurance,
        "ai_performance": ai_performance,
    })


@metrics_bp.route("/sla", methods=["GET"])
def sla_report():
    from app.services.sla_service import generate_sla_report
    batch_id = request.args.get("batch_id")
    report = generate_sla_report(batch_id=batch_id)
    return api_response(data=report)


@metrics_bp.route("/sla/trend", methods=["GET"])
def sla_trend():
    from app.services.sla_service import get_sla_trend
    trend = get_sla_trend()
    return api_response(data=trend)


@metrics_bp.route("/financial-health-score", methods=["GET"])
def financial_health_score():
    """Composite Financial Health Score (0-100) derived from weighted agent risk scores."""
    oid = get_operator_id()
    weights = {
        "revenue_leakage": 0.30,
        "fraud_detection": 0.30,
        "qos_monitor": 0.20,
        "churn_prediction": 0.20,
    }

    rows_q = db.session.query(
        AgentResult.agent_type,
        func.avg(AgentResult.risk_score).label("avg_risk"),
    ).filter(
        AgentResult.status == "completed",
        AgentResult.agent_type.in_(list(weights.keys())),
    )
    if oid:
        rows_q = rows_q.filter(AgentResult.operator_id == oid)
    rows = rows_q.group_by(AgentResult.agent_type).all()

    breakdown = {agent: 0.0 for agent in weights}
    for row in rows:
        breakdown[row.agent_type] = round(float(row.avg_risk or 0), 2)

    weighted_sum = sum(breakdown[a] * w for a, w in weights.items())
    fhs = round(max(0.0, min(100.0, 100.0 - weighted_sum)), 1)

    if fhs >= 90:
        grade = "A"
    elif fhs >= 80:
        grade = "B"
    elif fhs >= 70:
        grade = "C"
    elif fhs >= 60:
        grade = "D"
    else:
        grade = "F"

    top_risk_driver = max(breakdown, key=lambda a: breakdown[a])

    now = datetime.utcnow()
    trend = []
    for i in range(6, -1, -1):
        day_start = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        day_q = db.session.query(
            AgentResult.agent_type,
            func.avg(AgentResult.risk_score).label("avg_risk"),
        ).filter(
            AgentResult.status == "completed",
            AgentResult.agent_type.in_(list(weights.keys())),
            AgentResult.created_at >= day_start,
            AgentResult.created_at < day_end,
        )
        if oid:
            day_q = day_q.filter(AgentResult.operator_id == oid)
        day_rows = day_q.group_by(AgentResult.agent_type).all()
        day_bd = {a: 0.0 for a in weights}
        for r in day_rows:
            day_bd[r.agent_type] = float(r.avg_risk or 0)
        day_weighted = sum(day_bd[a] * w for a, w in weights.items())
        day_fhs = round(max(0.0, min(100.0, 100.0 - day_weighted)), 1)
        trend.append({"date": day_start.strftime("%Y-%m-%d"), "score": day_fhs})

    return api_response(data={
        "score": fhs,
        "grade": grade,
        "trend": trend,
        "top_risk_driver": top_risk_driver,
        "breakdown": breakdown,
    })


@metrics_bp.route("/impact-ledger", methods=["GET"])
def impact_ledger():
    """ROI Impact Ledger: fraud prevented + revenue recovered + churn averted (INR)."""
    hours = request.args.get("hours", 168, type=int)
    cutoff = datetime.utcnow() - timedelta(hours=min(hours, 720))
    oid = get_operator_id()

    # Operator ARPU for churn valuation (annualised)
    arpu = 200.0
    if oid:
        try:
            from app.models.operator import Operator
            op = Operator.query.get(oid)
            if op and op.arpu_inr:
                arpu = float(op.arpu_inr)
        except Exception:
            pass

    def _sum_loss(agent_type: str, multiplier: float = 1.0) -> float:
        q = Alert.query.filter(
            Alert.agent_type == agent_type,
            Alert.created_at >= cutoff,
        )
        if oid:
            q = q.filter(Alert.operator_id == oid)
        total = 0.0
        for a in q.all():
            meta = a.metadata_json or {}
            est = meta.get("estimated_loss") or 0
            try:
                total += float(est) * multiplier
            except (TypeError, ValueError):
                pass
        return total

    fraud_prevented = _sum_loss("fraud_detection", multiplier=10.0)
    revenue_recovered = _sum_loss("revenue_leakage", multiplier=1.0)

    # Churn averted: risk_pct × impacted_subscribers × annual ARPU
    churn_q = Alert.query.filter(
        Alert.agent_type == "churn_prediction",
        Alert.created_at >= cutoff,
    )
    if oid:
        churn_q = churn_q.filter(Alert.operator_id == oid)
    severity_risk = {"critical": 0.80, "high": 0.60, "medium": 0.40, "low": 0.20}
    churn_averted = 0.0
    for a in churn_q.all():
        meta = a.metadata_json or {}
        impacted = meta.get("impacted_subscribers") or 1
        risk_pct = severity_risk.get(a.severity or "medium", 0.40)
        try:
            churn_averted += risk_pct * float(impacted) * arpu * 12
        except (TypeError, ValueError):
            pass

    total_saved = fraud_prevented + revenue_recovered + churn_averted

    # 7-day daily trend (fraud + revenue only, for simplicity)
    now = datetime.utcnow()
    trend = []
    for i in range(6, -1, -1):
        day_start = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        day_total = 0.0
        for agent, mult in [("fraud_detection", 10.0), ("revenue_leakage", 1.0)]:
            dq = Alert.query.filter(
                Alert.agent_type == agent,
                Alert.created_at >= day_start,
                Alert.created_at < day_end,
            )
            if oid:
                dq = dq.filter(Alert.operator_id == oid)
            for a in dq.all():
                meta = a.metadata_json or {}
                est = meta.get("estimated_loss") or 0
                try:
                    day_total += float(est) * mult
                except (TypeError, ValueError):
                    pass
        trend.append({"date": day_start.strftime("%Y-%m-%d"), "total_inr": round(day_total, 0)})

    return api_response(data={
        "fraud_prevented_inr": round(fraud_prevented, 0),
        "revenue_recovered_inr": round(revenue_recovered, 0),
        "churn_averted_inr": round(churn_averted, 0),
        "total_saved_inr": round(total_saved, 0),
        "trend": trend,
        "hours": hours,
        "computed_at": datetime.utcnow().isoformat() + "Z",
    })
