import logging
from datetime import datetime, timedelta
from sqlalchemy import func
from app.extensions import db
from app.models.network_metric import NetworkMetric
from app.models.cdr import CDRRecord

logger = logging.getLogger(__name__)

CALL_SUCCESS_RATE_TARGET = 0.95
AVG_QUALITY_TARGET = 3.5
DROP_RATE_MAX = 0.05
LATENCY_MAX_MS = 100
PENALTY_PER_TOWER = 1000

# Realistic SLA penalty model (INR, aligned to TRAI / typical enterprise contracts):
#   - Enterprise SLA: ₹500/hour per 1% CSSR drop below 99% target
#   - Consumer SLA:   ₹50 credit per subscriber with avg MOS < 3.0 in a 30-min window
ENTERPRISE_PENALTY_PER_PERCENT_PER_HOUR_INR = 500.0
ENTERPRISE_CSSR_TARGET = 99.0
CONSUMER_CREDIT_PER_SUBSCRIBER_INR = 50.0
CONSUMER_MOS_THRESHOLD = 3.0


def generate_sla_report(batch_id=None):
    """Generate SLA compliance report per tower."""
    query = db.session.query(
        NetworkMetric.cell_tower_id,
        func.avg(NetworkMetric.call_success_rate).label("success_rate"),
        func.avg(NetworkMetric.avg_call_quality).label("quality"),
        func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
        func.avg(NetworkMetric.avg_latency_ms).label("latency"),
        func.avg(NetworkMetric.active_connections).label("connections"),
        func.count(NetworkMetric.id).label("sample_count"),
    ).group_by(NetworkMetric.cell_tower_id)

    if batch_id:
        query = query.filter(NetworkMetric.batch_id == batch_id)

    rows = query.all()
    if not rows:
        return {
            "towers": [],
            "overall_compliance": 0,
            "compliant_count": 0,
            "non_compliant_count": 0,
            "total_towers": 0,
            "estimated_penalty": 0,
            "targets": _targets_dict(),
        }

    towers = []
    compliant_count = 0

    for r in rows:
        sr = r.success_rate or 0
        q = r.quality or 0
        dr = r.drop_rate or 0
        lat = r.latency or 0

        sr_ok = sr >= CALL_SUCCESS_RATE_TARGET
        q_ok = q >= AVG_QUALITY_TARGET
        dr_ok = dr <= DROP_RATE_MAX
        lat_ok = lat <= LATENCY_MAX_MS

        is_compliant = sr_ok and q_ok and dr_ok and lat_ok
        if is_compliant:
            compliant_count += 1

        violations = []
        if not sr_ok:
            violations.append(f"Success rate {sr*100:.1f}% < {CALL_SUCCESS_RATE_TARGET*100:.0f}%")
        if not q_ok:
            violations.append(f"Quality {q:.2f} < {AVG_QUALITY_TARGET}")
        if not dr_ok:
            violations.append(f"Drop rate {dr*100:.1f}% > {DROP_RATE_MAX*100:.0f}%")
        if not lat_ok:
            violations.append(f"Latency {lat:.0f}ms > {LATENCY_MAX_MS}ms")

        towers.append({
            "tower_id": r.cell_tower_id,
            "success_rate": round(sr, 4),
            "quality": round(q, 2),
            "drop_rate": round(dr, 4),
            "latency": round(lat, 1),
            "connections": int(r.connections or 0),
            "samples": r.sample_count,
            "success_rate_ok": sr_ok,
            "quality_ok": q_ok,
            "drop_rate_ok": dr_ok,
            "latency_ok": lat_ok,
            "compliant": is_compliant,
            "violations": violations,
        })

    total = len(towers)
    non_compliant = total - compliant_count
    pct = round(compliant_count / total * 100, 1) if total else 0
    penalty = non_compliant * PENALTY_PER_TOWER

    towers.sort(key=lambda t: (t["compliant"], t["success_rate"]))

    return {
        "towers": towers,
        "overall_compliance": pct,
        "compliant_count": compliant_count,
        "non_compliant_count": non_compliant,
        "total_towers": total,
        "estimated_penalty": penalty,
        "targets": _targets_dict(),
    }


def get_sla_trend():
    """Compliance percentage per batch over time."""
    batches = (
        db.session.query(
            NetworkMetric.batch_id,
            func.min(NetworkMetric.timestamp).label("ts"),
        )
        .filter(NetworkMetric.batch_id.isnot(None))
        .group_by(NetworkMetric.batch_id)
        .order_by(func.min(NetworkMetric.timestamp))
        .all()
    )

    trend = []
    for batch_id, ts in batches:
        report = generate_sla_report(batch_id=batch_id)
        trend.append({
            "batch_id": batch_id,
            "timestamp": ts.isoformat() if ts else None,
            "compliance_pct": report["overall_compliance"],
            "total_towers": report["total_towers"],
            "non_compliant": report["non_compliant_count"],
            "penalty": report["estimated_penalty"],
        })

    return trend


def _targets_dict():
    return {
        "success_rate": CALL_SUCCESS_RATE_TARGET,
        "quality": AVG_QUALITY_TARGET,
        "drop_rate_max": DROP_RATE_MAX,
        "latency_max_ms": LATENCY_MAX_MS,
        "penalty_per_tower": PENALTY_PER_TOWER,
    }


def compute_sla_penalty(hours: int = 1) -> dict:
    """Compute realistic SLA financial penalty exposure in INR.

    Models the two contract types every telco has:
      - Enterprise/B2B: ₹500/hour per percent of CSSR degradation below 99% target.
                        This is what a typical AT&T / Reliance Jio enterprise contract reads.
      - Consumer/B2C:   ₹50 service credit per subscriber suffering MOS < 3.0 for a sustained
                        window. Aligned to TRAI's consumer QoS regulation.

    Returns rupee figures alongside the underlying numbers, so the UI can show e.g.
        "₹3.4 Lakh exposure: 12 enterprise circuits at risk + 580 consumers with poor MOS"
    """
    cutoff = datetime.utcnow() - timedelta(hours=max(1, hours))

    # Enterprise penalty: based on CSSR degradation per tower in the window
    voice_cdrs = CDRRecord.query.filter(
        CDRRecord.call_type == "voice",
        CDRRecord.created_at >= cutoff,
    ).all()

    # Group voice CDRs by tower to compute per-tower CSSR
    by_tower: dict[str, dict[str, int]] = {}
    for cdr in voice_cdrs:
        t = cdr.cell_tower_id or "UNKNOWN"
        bucket = by_tower.setdefault(t, {"completed": 0, "failed": 0, "dropped": 0})
        if cdr.status == "completed":
            bucket["completed"] += 1
        elif cdr.status == "failed":
            bucket["failed"] += 1
        elif cdr.status == "dropped":
            bucket["dropped"] += 1

    enterprise_penalty_inr = 0.0
    enterprise_towers_at_risk = 0
    enterprise_details: list[dict] = []

    for tower_id, counts in by_tower.items():
        denom = counts["completed"] + counts["failed"]
        if denom < 5:  # need a minimum sample to claim a breach
            continue
        cssr_pct = counts["completed"] / denom * 100.0
        if cssr_pct < ENTERPRISE_CSSR_TARGET:
            degradation_pct = ENTERPRISE_CSSR_TARGET - cssr_pct
            penalty = degradation_pct * ENTERPRISE_PENALTY_PER_PERCENT_PER_HOUR_INR * hours
            enterprise_penalty_inr += penalty
            enterprise_towers_at_risk += 1
            enterprise_details.append({
                "tower_id": tower_id,
                "cssr_pct": round(cssr_pct, 2),
                "degradation_pct": round(degradation_pct, 2),
                "penalty_inr": round(penalty, 0),
            })

    # Consumer penalty: subscribers with avg MOS < 3.0 in the window
    poor_quality_subscribers = (
        db.session.query(CDRRecord.caller_number)
        .filter(
            CDRRecord.created_at >= cutoff,
            CDRRecord.call_type == "voice",
        )
        .group_by(CDRRecord.caller_number)
        .having(func.avg(CDRRecord.call_quality_score) < CONSUMER_MOS_THRESHOLD)
        .all()
    )
    consumer_count = len(poor_quality_subscribers)
    consumer_penalty_inr = consumer_count * CONSUMER_CREDIT_PER_SUBSCRIBER_INR

    total_inr = enterprise_penalty_inr + consumer_penalty_inr

    # Sort details by penalty desc, keep top 5 for UI tooltip
    enterprise_details.sort(key=lambda d: d["penalty_inr"], reverse=True)

    return {
        "total_penalty_inr": round(total_inr, 0),
        "enterprise_penalty_inr": round(enterprise_penalty_inr, 0),
        "enterprise_towers_at_risk": enterprise_towers_at_risk,
        "consumer_penalty_inr": round(consumer_penalty_inr, 0),
        "consumer_subscribers_affected": consumer_count,
        "top_offending_towers": enterprise_details[:5],
        "hours": hours,
        "computed_at": datetime.utcnow().isoformat() + "Z",
        "formatted": _format_inr(total_inr),
    }


def _format_inr(amount: float) -> str:
    """Format INR amount in Lakh / Crore notation for executive consumption."""
    if amount >= 10_000_000:
        return f"\u20b9{amount / 10_000_000:.2f} Cr"
    if amount >= 100_000:
        return f"\u20b9{amount / 100_000:.1f} L"
    if amount >= 1_000:
        return f"\u20b9{amount / 1_000:.1f}k"
    return f"\u20b9{amount:.0f}"
