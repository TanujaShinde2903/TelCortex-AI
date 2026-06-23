"""
churn_outlook_service — aggregate churn intelligence from subscriber_churn_scores.

Public API:
    get_churn_outlook(operator_id)          -> dict (KPIs + top drivers + recommended focus)
    get_high_risk_customers(operator_id, limit) -> list[dict] (sorted by churn_probability desc)

No model retraining or scoring is performed here.  All data is read from the
existing subscriber_churn_scores table that is populated by churn_scoring_service.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

logger = logging.getLogger(__name__)

# ── Feature → human-readable focus label ───────────────────────────── #
_FOCUS_MAP: dict[str, str] = {
    "dropped_call_ratio":       "Network Quality",
    "call_drop_trend_7d":       "Network Quality",
    "recent_qos_risk_avg_7d":   "QoS Monitoring",
    "avg_quality_score":        "QoS Monitoring",
    "quality_trend_slope":      "QoS Monitoring",
    "signal_trend_slope":       "Signal Coverage",
    "avg_signal_strength":      "Signal Coverage",
    "usage_trend_30d":          "Usage Retention",
    "data_usage_trend_30d":     "Data Retention",
    "complaint_count_30d":      "Customer Support",
    "recent_churn_risk_avg_7d": "Proactive Outreach",
    "recharge_delay_days":      "Billing Engagement",
    "arpu":                     "Revenue Optimisation",
    "days_since_last_activity": "Re-engagement",
    "anomaly_count":            "Anomaly Remediation",
    "international_call_ratio": "International Plan Review",
    "total_sms":                "Engagement",
    "total_calls":              "Usage Retention",
    "avg_billing_amount":       "Billing Engagement",
    "account_age_days":         "Loyalty Programme",
}

_DEFAULT_FOCUS = "Network Quality"
_TOP_DRIVERS_N = 5          # number of drivers to return


def get_churn_outlook(operator_id: str = "default") -> dict[str, Any]:
    """
    Aggregate churn KPIs and top SHAP drivers for one operator.

    Returns:
        {
            total_subscribers: int,
            high_risk_subscribers: int,
            expected_churners_30d: float,
            revenue_at_risk: float,
            top_churn_drivers: [{"feature": str, "impact_pct": int}, ...],
            recommended_focus: str,
        }
    """
    from app.models.churn_ml_models import SubscriberChurnScore

    all_rows = (
        SubscriberChurnScore.query
        .filter_by(operator_id=operator_id)
        .with_entities(
            SubscriberChurnScore.churn_probability,
            SubscriberChurnScore.risk_tier,
            SubscriberChurnScore.shap_top_drivers,
            SubscriberChurnScore.feature_snapshot,
        )
        .all()
    )

    total_subscribers = len(all_rows)
    if total_subscribers == 0:
        logger.info("[OUTLOOK] no scored subscribers for operator=%s", operator_id)
        return _empty_outlook()

    # ── KPI aggregation ──────────────────────────────────────────────── #
    expected_churn = 0.0
    high_risk_count = 0
    revenue_at_risk = 0.0
    shap_accumulator: dict[str, float] = defaultdict(float)

    for row in all_rows:
        prob = float(row.churn_probability or 0.0)
        expected_churn += prob

        tier = (row.risk_tier or "low").lower()
        if tier in ("high", "critical"):
            high_risk_count += 1

            # Revenue at risk: monthly billing proxy from feature_snapshot
            snap = row.feature_snapshot or {}
            avg_billing = float(snap.get("avg_billing_amount") or 0.0)
            revenue_at_risk += avg_billing * 30.0

            # Accumulate SHAP impacts from high-risk rows only
            drivers = row.shap_top_drivers or []
            for d in drivers:
                feature = d.get("feature") or ""
                impact = abs(float(d.get("shap_impact") or 0.0))
                if feature:
                    shap_accumulator[feature] += impact

    # ── SHAP driver normalisation ─────────────────────────────────────── #
    grand_total = sum(shap_accumulator.values()) or 1.0
    sorted_drivers = sorted(
        shap_accumulator.items(), key=lambda kv: kv[1], reverse=True
    )[:_TOP_DRIVERS_N]

    top_churn_drivers = [
        {
            "feature": feat,
            "impact_pct": max(1, round(100.0 * impact / grand_total)),
        }
        for feat, impact in sorted_drivers
    ]

    # ── Recommended focus ─────────────────────────────────────────────── #
    top_feature = sorted_drivers[0][0] if sorted_drivers else ""
    recommended_focus = _FOCUS_MAP.get(top_feature, _DEFAULT_FOCUS)

    logger.info(
        "[OUTLOOK] operator=%s total=%d high_risk=%d expected_churn=%.1f "
        "revenue_at_risk=%.0f top_driver=%s focus=%s",
        operator_id, total_subscribers, high_risk_count,
        expected_churn, revenue_at_risk,
        top_feature or "none", recommended_focus,
    )

    return {
        "total_subscribers": total_subscribers,
        "high_risk_subscribers": high_risk_count,
        "expected_churners_30d": round(expected_churn, 1),
        "revenue_at_risk": round(revenue_at_risk, 2),
        "top_churn_drivers": top_churn_drivers,
        "recommended_focus": recommended_focus,
    }


def get_high_risk_customers(
    operator_id: str = "default",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """
    Return high-risk subscribers sorted by churn_probability descending.

    Each item contains:
        subscriber_id, churn_probability, risk_tier, retention_action,
        top_shap_driver (first element of shap_top_drivers or None)
    """
    from app.models.churn_ml_models import SubscriberChurnScore

    limit = max(1, min(limit, 500))

    rows = (
        SubscriberChurnScore.query
        .filter(
            SubscriberChurnScore.operator_id == operator_id,
            SubscriberChurnScore.risk_tier.in_(["high", "critical"]),
        )
        .order_by(SubscriberChurnScore.churn_probability.desc())
        .limit(limit)
        .all()
    )

    result = []
    for row in rows:
        drivers = row.shap_top_drivers or []
        top_driver = drivers[0] if drivers else None
        result.append({
            "subscriber_id":    row.subscriber_id,
            "churn_probability": round(float(row.churn_probability or 0.0), 4),
            "risk_tier":        row.risk_tier,
            "retention_action": row.retention_action,
            "top_shap_driver":  top_driver,
        })

    logger.info(
        "[OUTLOOK] get_high_risk_customers operator=%s returned=%d limit=%d",
        operator_id, len(result), limit,
    )
    return result


# ── Internal helpers ────────────────────────────────────────────────── #

def _empty_outlook() -> dict[str, Any]:
    return {
        "total_subscribers": 0,
        "high_risk_subscribers": 0,
        "expected_churners_30d": 0.0,
        "revenue_at_risk": 0.0,
        "top_churn_drivers": [],
        "recommended_focus": _DEFAULT_FOCUS,
    }
