import logging
from collections import Counter
from datetime import datetime
from typing import Optional
from app.extensions import db
from app.models.subscriber_profile import SubscriberProfile

logger = logging.getLogger(__name__)


def _running_avg(old_avg: float, old_count: int, new_value: float) -> float:
    """Incremental mean: avoids re-scanning all history."""
    return (old_avg * old_count + new_value) / (old_count + 1)


def get_profile(phone_number: str, operator_id: str = "default") -> Optional[SubscriberProfile]:
    return SubscriberProfile.query.filter_by(
        subscriber_id=phone_number, operator_id=operator_id or "default",
    ).first()


def get_profile_dict(phone_number: str, operator_id: str = "default") -> Optional[dict]:
    profile = get_profile(phone_number, operator_id=operator_id or "default")
    return profile.to_profile_dict() if profile else None


def preload_profiles(subscriber_ids: list[str], operator_id: str = "default") -> dict[tuple[str, str], SubscriberProfile]:
    """Fetch SubscriberProfile rows for one tenant. Keys are (operator_id, subscriber_id)."""
    oid = operator_id or "default"
    ids = [sid for sid in subscriber_ids if sid and sid != "unknown"]
    if not ids:
        return {}
    rows = SubscriberProfile.query.filter(
        SubscriberProfile.subscriber_id.in_(ids),
        SubscriberProfile.operator_id == oid,
    ).all()
    return {(p.operator_id, p.subscriber_id): p for p in rows}


def update_profile(
    cdr_data: dict,
    avg_risk: float = 0.0,
    was_flagged: bool = False,
    profile_obj_cache: dict | None = None,
):
    """Upsert subscriber profile using running averages from a single CDR dict.

    Should be called after agent analysis so avg_risk is available.

    If ``profile_obj_cache`` is provided (a dict of (operator_id, subscriber_id) -> SubscriberProfile),
    it is used as an in-memory lookup to avoid a per-record SELECT — a major win for
    large batches. New profiles are added to the cache so subsequent rows for the
    same subscriber within the batch reuse the same instance.
    """
    caller = cdr_data.get("caller_number", "")
    if not caller or caller == "unknown":
        return None

    oid = cdr_data.get("operator_id") or "default"
    cache_key = (oid, caller)

    profile: SubscriberProfile | None
    if profile_obj_cache is not None:
        profile = profile_obj_cache.get(cache_key)
    else:
        profile = get_profile(caller, oid)

    if not profile:
        profile = SubscriberProfile(subscriber_id=caller, operator_id=oid)
        db.session.add(profile)
        if profile_obj_cache is not None:
            profile_obj_cache[cache_key] = profile

    n = profile._total_records or 0
    call_type = cdr_data.get("call_type", "voice")
    duration = cdr_data.get("duration_seconds", 0)
    billing = cdr_data.get("billing_amount", 0)
    quality = cdr_data.get("call_quality_score", 0)
    signal = cdr_data.get("signal_strength", 0)
    is_intl = cdr_data.get("is_international", False)
    status = cdr_data.get("status", "completed")
    tower = cdr_data.get("cell_tower_id", "")

    if call_type == "voice":
        profile.total_calls = (profile.total_calls or 0) + 1
    elif call_type == "sms":
        profile.total_sms = (profile.total_sms or 0) + 1
    elif call_type == "data":
        profile.total_data_sessions = (profile.total_data_sessions or 0) + 1

    profile.avg_call_duration = round(_running_avg(profile.avg_call_duration or 0, n, duration), 1)
    profile.avg_billing_amount = round(_running_avg(profile.avg_billing_amount or 0, n, billing), 4)
    profile.avg_quality_score = round(_running_avg(profile.avg_quality_score or 0, n, quality), 2)
    profile.avg_signal_strength = round(_running_avg(profile.avg_signal_strength or 0, n, signal), 1)

    profile._total_records = n + 1
    if is_intl:
        profile._intl_count = (profile._intl_count or 0) + 1
    if status in ("dropped", "failed"):
        profile._dropped_count = (profile._dropped_count or 0) + 1

    total = profile._total_records
    profile.international_call_ratio = round((profile._intl_count or 0) / total, 4)
    profile.dropped_call_ratio = round((profile._dropped_count or 0) / total, 4)

    tower_counts = profile._tower_counts or {}
    tower_counts[tower] = tower_counts.get(tower, 0) + 1
    profile._tower_counts = tower_counts
    top_towers = Counter(tower_counts).most_common(5)
    profile.frequent_towers = [t for t, _ in top_towers]

    if avg_risk > 0:
        profile._risk_sum = (profile._risk_sum or 0) + avg_risk
        profile._risk_count = (profile._risk_count or 0) + 1
        profile.risk_score_avg = round(profile._risk_sum / profile._risk_count, 1)

    if was_flagged:
        profile.anomaly_count = (profile.anomaly_count or 0) + 1

    profile.last_seen = datetime.utcnow()

    return profile


def update_profile_risk(phone_number: str, avg_risk: float, was_flagged: bool, operator_id: str = "default"):
    """Update just the risk stats after agents have run (if profile already exists)."""
    profile = get_profile(phone_number, operator_id=operator_id or "default")
    if not profile:
        return

    if avg_risk > 0:
        profile._risk_sum = (profile._risk_sum or 0) + avg_risk
        profile._risk_count = (profile._risk_count or 0) + 1
        profile.risk_score_avg = round(profile._risk_sum / profile._risk_count, 1)

    if was_flagged:
        profile.anomaly_count = (profile.anomaly_count or 0) + 1


def get_deviation_score(cdr_data: dict, profile_dict: dict) -> dict:
    """Compare a new CDR against the subscriber's baseline.

    Returns a dict of deviation signals (0-1 each) and an overall score.
    """
    if not profile_dict or profile_dict.get("total_records", 0) < 3:
        return {"overall": 0.0, "has_baseline": False}

    deviations = {}

    # Duration deviation
    avg_dur = profile_dict.get("avg_call_duration", 0) or 1
    cur_dur = cdr_data.get("duration_seconds", 0)
    deviations["duration"] = min(1.0, abs(cur_dur - avg_dur) / max(avg_dur * 3, 1))

    # Billing deviation
    avg_bill = profile_dict.get("avg_billing_amount", 0) or 0.01
    cur_bill = cdr_data.get("billing_amount", 0)
    deviations["billing"] = min(1.0, abs(cur_bill - avg_bill) / max(avg_bill * 5, 0.01))

    # Tower novelty: is current tower in subscriber's usual set?
    freq_towers = profile_dict.get("frequent_towers", [])
    cur_tower = cdr_data.get("cell_tower_id", "")
    deviations["tower_novelty"] = 0.0 if cur_tower in freq_towers else 0.7

    # International usage spike
    baseline_intl = profile_dict.get("international_call_ratio", 0)
    is_intl = 1.0 if cdr_data.get("is_international", False) else 0.0
    if is_intl > 0 and baseline_intl < 0.05:
        deviations["international_spike"] = 0.8
    elif is_intl > 0 and baseline_intl < 0.2:
        deviations["international_spike"] = 0.4
    else:
        deviations["international_spike"] = 0.0

    # Quality deviation
    avg_q = profile_dict.get("avg_quality_score", 3.0) or 3.0
    cur_q = cdr_data.get("call_quality_score", 3.0)
    quality_drop = max(0, avg_q - cur_q)
    deviations["quality_drop"] = min(1.0, quality_drop / 2.0)

    weights = {
        "duration": 0.2,
        "billing": 0.25,
        "tower_novelty": 0.2,
        "international_spike": 0.2,
        "quality_drop": 0.15,
    }
    overall = sum(deviations[k] * weights[k] for k in weights)

    return {
        "overall": round(min(1.0, overall), 3),
        "has_baseline": True,
        **{k: round(v, 3) for k, v in deviations.items()},
    }
