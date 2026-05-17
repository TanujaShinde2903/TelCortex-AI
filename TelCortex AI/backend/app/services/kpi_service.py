"""Industry-standard telecom KPI computation.

Produces the four KPIs every real NOC tracks on wall monitors:
  - CSSR (Call Setup Success Rate)
  - TCH Drop Rate (Traffic Channel Drop Rate)
  - MOS (Mean Opinion Score, derived from call_quality_score)
  - Network Availability (% of towers within drop-rate SLA)

Industry thresholds (used by the frontend KPIBar for Red/Amber/Green):
  CSSR: Green >= 99.0%, Amber 98.0-99.0%, Red < 98.0%
  TCH Drop: Green <= 1.0%, Amber 1.0-2.0%, Red > 2.0%
  MOS: Green >= 4.0, Amber 3.5-4.0, Red < 3.5
  Availability: Green >= 99.5%, Amber 99.0-99.5%, Red < 99.0%
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func

from app.extensions import db
from app.models.cdr import CDRRecord
from app.models.network_metric import NetworkMetric

logger = logging.getLogger(__name__)

# Industry-standard thresholds (telcoms use these globally)
KPI_THRESHOLDS = {
    "cssr": {"green": 99.0, "amber": 98.0},
    "tch_drop_rate": {"green": 1.0, "amber": 2.0},  # lower is better
    "mos": {"green": 4.0, "amber": 3.5},
    "availability": {"green": 99.5, "amber": 99.0},
}

# Tower considered "available" if its drop rate is below this threshold
AVAILABILITY_DROP_THRESHOLD = 0.02  # 2%


def _grade(value: float, threshold_key: str, lower_is_better: bool = False) -> str:
    """Map a KPI value to a Red/Amber/Green grade."""
    t = KPI_THRESHOLDS[threshold_key]
    if lower_is_better:
        if value <= t["green"]:
            return "green"
        if value <= t["amber"]:
            return "amber"
        return "red"
    if value >= t["green"]:
        return "green"
    if value >= t["amber"]:
        return "amber"
    return "red"


def compute_telecom_kpis(hours: int = 1) -> dict[str, Any]:
    """Compute the 4 standard telecom KPIs over the last N hours."""
    cutoff = datetime.utcnow() - timedelta(hours=max(1, min(hours, 168)))

    # Voice CDRs in the window (CSSR/TCH metrics apply to voice only)
    voice_query = CDRRecord.query.filter(
        CDRRecord.call_type == "voice",
        CDRRecord.created_at >= cutoff,
    )
    total_voice = voice_query.count()

    if total_voice == 0:
        # Fall back to all CDRs (for fresh demos) to avoid showing 0 everywhere
        voice_query = CDRRecord.query.filter(CDRRecord.created_at >= cutoff)
        total_voice = voice_query.count()

    completed = voice_query.filter(CDRRecord.status == "completed").count()
    dropped = voice_query.filter(CDRRecord.status == "dropped").count()
    failed = voice_query.filter(CDRRecord.status == "failed").count()

    # CSSR = completed / (completed + failed). Failed setups are the denominator.
    cssr_pct = (completed / (completed + failed) * 100) if (completed + failed) > 0 else 0.0
    # TCH Drop Rate = dropped / (completed + dropped). Drops during active calls.
    tch_drop_pct = (dropped / (completed + dropped) * 100) if (completed + dropped) > 0 else 0.0

    # MOS proxy: average call_quality_score (0-5 already maps onto MOS 1-5)
    avg_quality = db.session.query(func.avg(CDRRecord.call_quality_score)).filter(
        CDRRecord.created_at >= cutoff
    ).scalar() or 0.0
    mos = round(max(1.0, float(avg_quality)), 2)

    # Network Availability: % of towers with drop_rate below 2%
    tower_health = (
        db.session.query(
            NetworkMetric.cell_tower_id,
            func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
        )
        .group_by(NetworkMetric.cell_tower_id)
        .all()
    )
    total_towers = len(tower_health)
    available_towers = sum(1 for t in tower_health if (t.drop_rate or 0) < AVAILABILITY_DROP_THRESHOLD)
    availability_pct = (available_towers / total_towers * 100) if total_towers > 0 else 100.0

    # Round display values
    cssr_pct = round(cssr_pct, 2)
    tch_drop_pct = round(tch_drop_pct, 2)
    availability_pct = round(availability_pct, 2)

    return {
        "hours": hours,
        "total_voice_records": total_voice,
        "cssr": {
            "value": cssr_pct,
            "unit": "%",
            "grade": _grade(cssr_pct, "cssr"),
            "label": "Call Setup Success Rate",
            "description": "Industry target: 99%+",
        },
        "tch_drop_rate": {
            "value": tch_drop_pct,
            "unit": "%",
            "grade": _grade(tch_drop_pct, "tch_drop_rate", lower_is_better=True),
            "label": "TCH Drop Rate",
            "description": "Industry target: < 1%",
        },
        "mos": {
            "value": mos,
            "unit": "",
            "grade": _grade(mos, "mos"),
            "label": "Mean Opinion Score",
            "description": "Industry target: 4.0+",
        },
        "availability": {
            "value": availability_pct,
            "unit": "%",
            "grade": _grade(availability_pct, "availability"),
            "label": "Network Availability",
            "description": "Towers within SLA (drop < 2%)",
            "available_towers": available_towers,
            "total_towers": total_towers,
        },
        "computed_at": datetime.utcnow().isoformat() + "Z",
    }
