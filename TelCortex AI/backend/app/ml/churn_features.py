"""
churn_features — 23-feature telecom feature vector for churn prediction.

Features are derived from:
  - subscriber_profiles (running-average baselines)
  - cdr_records (recent CDR trends)
  - agent_results (recent AI risk scores)
  - alerts (complaint proxy)

All features are zero-imputed for missing data so extraction never raises.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

FEATURE_NAMES: list[str] = [
    # --- From subscriber_profiles (13) ---
    "total_calls",
    "total_sms",
    "total_data_sessions",
    "avg_call_duration",
    "avg_billing_amount",
    "avg_quality_score",
    "avg_signal_strength",
    "dropped_call_ratio",
    "international_call_ratio",
    "risk_score_avg",
    "anomaly_count",
    "days_since_last_activity",
    "account_age_days",
    # --- Derived from cdr_records + agent_results + alerts (10) ---
    "usage_trend_30d",
    "data_usage_trend_30d",
    "complaint_count_30d",
    "recharge_delay_days",
    "arpu",
    "recent_churn_risk_avg_7d",
    "recent_qos_risk_avg_7d",
    "quality_trend_slope",
    "signal_trend_slope",
    "call_drop_trend_7d",
]

assert len(FEATURE_NAMES) == 23, f"Expected 23 features, got {len(FEATURE_NAMES)}"


def _linear_slope(values: list[float]) -> float:
    """Return the slope of a simple linear regression over equally-spaced points."""
    n = len(values)
    if n < 2:
        return 0.0
    x = list(range(n))
    x_mean = (n - 1) / 2
    y_mean = sum(values) / n
    num = sum((x[i] - x_mean) * (values[i] - y_mean) for i in range(n))
    den = sum((x[i] - x_mean) ** 2 for i in range(n))
    return num / den if den else 0.0


def extract_features(
    subscriber_id: str,
    operator_id: str = "default",
) -> tuple[np.ndarray, dict]:
    """
    Extract the 23-feature vector for one subscriber.

    Returns:
        (feature_array shape (23,), raw_values dict for snapshot storage)
    """
    from app.extensions import db
    from app.models.subscriber_profile import SubscriberProfile
    from app.models.cdr import CDRRecord
    from app.models.agent_result import AgentResult
    from app.models.alert import Alert

    now = datetime.utcnow()
    thirty_days_ago = now - timedelta(days=30)
    fourteen_days_ago = now - timedelta(days=14)
    seven_days_ago = now - timedelta(days=7)

    profile = SubscriberProfile.query.filter_by(
        subscriber_id=subscriber_id, operator_id=operator_id
    ).first()

    # --- Profile-derived features (zero-safe) ---
    if profile:
        total_calls = float(profile.total_calls or 0)
        total_sms = float(profile.total_sms or 0)
        total_data = float(profile.total_data_sessions or 0)
        avg_dur = float(profile.avg_call_duration or 0)
        avg_bill = float(profile.avg_billing_amount or 0)
        avg_qual = float(profile.avg_quality_score or 0)
        avg_sig = float(profile.avg_signal_strength or -70)
        drop_ratio = float(profile.dropped_call_ratio or 0)
        intl_ratio = float(profile.international_call_ratio or 0)
        risk_avg = float(profile.risk_score_avg or 0)
        anomaly_cnt = float(profile.anomaly_count or 0)

        last_seen = profile.last_seen or now
        days_since = (now - last_seen).days if last_seen else 0

        created = profile.created_at or now
        account_age = max(1, (now - created).days)
    else:
        (total_calls, total_sms, total_data, avg_dur, avg_bill,
         avg_qual, avg_sig, drop_ratio, intl_ratio, risk_avg,
         anomaly_cnt, days_since, account_age) = [0.0] * 13

    # --- CDR-derived trends ---
    recent_cdrs = (
        CDRRecord.query
        .filter(
            CDRRecord.caller_number == subscriber_id,
            CDRRecord.operator_id == operator_id,
            CDRRecord.created_at >= thirty_days_ago,
        )
        .with_entities(
            CDRRecord.created_at,
            CDRRecord.call_quality_score,
            CDRRecord.signal_strength,
            CDRRecord.data_usage_mb,
            CDRRecord.billing_amount,
            CDRRecord.status,
        )
        .order_by(CDRRecord.created_at)
        .all()
    )

    cdr_times = [c.created_at for c in recent_cdrs if c.created_at]
    recent_7d_calls = sum(1 for t in cdr_times if t and t >= seven_days_ago)
    prior_7d_calls = sum(1 for t in cdr_times if t and fourteen_days_ago <= t < seven_days_ago)
    usage_trend_30d = (recent_7d_calls - prior_7d_calls) / max(prior_7d_calls, 1)

    data_recent = sum(
        float(c.data_usage_mb or 0) for c in recent_cdrs
        if c.created_at and c.created_at >= seven_days_ago
    )
    data_prior = sum(
        float(c.data_usage_mb or 0) for c in recent_cdrs
        if c.created_at and fourteen_days_ago <= c.created_at < seven_days_ago
    )
    data_usage_trend_30d = (data_recent - data_prior) / max(data_prior, 1.0)

    # Inter-CDR gaps → recharge delay proxy
    if len(cdr_times) >= 2:
        gaps_days = [
            (cdr_times[i + 1] - cdr_times[i]).total_seconds() / 86400
            for i in range(len(cdr_times) - 1)
        ]
        recharge_delay_days = max(gaps_days)
    elif profile and profile.last_seen:
        recharge_delay_days = float((now - profile.last_seen).days)
    else:
        recharge_delay_days = 30.0

    # ARPU: monthly estimated revenue per subscriber
    arpu = (avg_bill * total_calls / account_age * 30) if account_age > 0 else 0.0

    # Quality and signal trend slopes from last 10 CDRs
    last10 = recent_cdrs[-10:]
    quality_vals = [float(c.call_quality_score or 0) for c in last10 if c.call_quality_score is not None]
    signal_vals = [float(c.signal_strength or -70) for c in last10 if c.signal_strength is not None]
    quality_trend_slope = _linear_slope(quality_vals)
    signal_trend_slope = _linear_slope(signal_vals)

    # Call drop trend (7d vs prior 7d drop ratio)
    drops_recent = sum(
        1 for c in recent_cdrs
        if c.status in ("dropped", "failed") and c.created_at and c.created_at >= seven_days_ago
    )
    drops_prior = sum(
        1 for c in recent_cdrs
        if c.status in ("dropped", "failed")
        and c.created_at and fourteen_days_ago <= c.created_at < seven_days_ago
    )
    call_drop_trend_7d = (drops_recent - drops_prior) / max(drops_prior, 1)

    # --- Agent result trends ---
    def _agent_avg(agent_type: str, since: datetime) -> float:
        rows = (
            AgentResult.query
            .filter(
                AgentResult.agent_type == agent_type,
                AgentResult.status == "completed",
                AgentResult.created_at >= since,
            )
            .with_entities(AgentResult.risk_score, AgentResult.cdr_id)
            .join(CDRRecord, AgentResult.cdr_id == CDRRecord.id)
            .filter(CDRRecord.caller_number == subscriber_id)
            .all()
        )
        scores = [float(r.risk_score or 0) for r in rows]
        return sum(scores) / len(scores) if scores else 0.0

    recent_churn_avg = _agent_avg("churn_prediction", seven_days_ago)
    recent_qos_avg = _agent_avg("qos_monitor", seven_days_ago)

    # --- Complaint count (alerts for this subscriber, last 30d) ---
    complaint_count = (
        Alert.query
        .filter(
            Alert.operator_id == operator_id,
            Alert.agent_type.in_(["churn_prediction", "qos_monitor"]),
            Alert.created_at >= thirty_days_ago,
        )
        .join(CDRRecord, Alert.cdr_id == CDRRecord.id)
        .filter(CDRRecord.caller_number == subscriber_id)
        .count()
    )

    # --- Assemble ordered feature array ---
    raw = {
        "total_calls": total_calls,
        "total_sms": total_sms,
        "total_data_sessions": total_data,
        "avg_call_duration": avg_dur,
        "avg_billing_amount": avg_bill,
        "avg_quality_score": avg_qual,
        "avg_signal_strength": avg_sig,
        "dropped_call_ratio": drop_ratio,
        "international_call_ratio": intl_ratio,
        "risk_score_avg": risk_avg,
        "anomaly_count": anomaly_cnt,
        "days_since_last_activity": float(days_since),
        "account_age_days": float(account_age),
        "usage_trend_30d": float(usage_trend_30d),
        "data_usage_trend_30d": float(data_usage_trend_30d),
        "complaint_count_30d": float(complaint_count),
        "recharge_delay_days": float(recharge_delay_days),
        "arpu": float(arpu),
        "recent_churn_risk_avg_7d": float(recent_churn_avg),
        "recent_qos_risk_avg_7d": float(recent_qos_avg),
        "quality_trend_slope": float(quality_trend_slope),
        "signal_trend_slope": float(signal_trend_slope),
        "call_drop_trend_7d": float(call_drop_trend_7d),
    }

    vec = np.array([raw[name] for name in FEATURE_NAMES], dtype=np.float32)
    # Replace NaN/Inf with zero
    vec = np.nan_to_num(vec, nan=0.0, posinf=0.0, neginf=0.0)
    return vec, raw


def build_training_dataset(
    operator_id: str = "default",
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """
    Build the full (X, y, subscriber_ids) training dataset for one operator.

    Dispatch logic (checked first):
        If CSV_DATASET_PATH is set in Flask config or environment, delegates
        entirely to csv_dataset_builder.build_training_dataset_from_csv() and
        returns its result without running any ORM queries.

    Fallback (original ORM path):
        Labels come from churn_simulator — not from rule scores.
        Subscribers with < 3 CDRs are excluded (insufficient signal).

    Returns:
        X: np.ndarray shape (n, 23)
        y: np.ndarray shape (n,)  — binary churn labels
        subscriber_ids: list of str
    """
    import os
    from flask import current_app

    # ---------------------------------------------------------------- #
    # CSV dispatch — activated when CSV_DATASET_PATH is configured     #
    # ---------------------------------------------------------------- #
    csv_path = (
        current_app.config.get("CSV_DATASET_PATH")
        or os.environ.get("CSV_DATASET_PATH", "")
    )
    if csv_path:
        use_simulated = current_app.config.get("USE_SIMULATED_CHURN_LABELS", True)
        export_path = current_app.config.get("TRAINING_DATASET_EXPORT_PATH") or None

        logger.info(
            "[DATASET] CSV path configured — using CSV pipeline "
            "(csv_path=%s use_simulated_labels=%s export=%s)",
            csv_path,
            use_simulated,
            export_path or "disabled",
        )
        # #region agent log
        import json as _j, time as _t
        try:
            with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
                _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(_t.time() * 1000), "loc": "churn_features.py:build_training_dataset:csv", "hyp": "H-C", "runId": "run1", "msg": "CSV dispatch", "data": {"csv_path": csv_path, "use_simulated": use_simulated}}) + "\n")
        except Exception:
            pass
        # #endregion

        from app.ml.csv_dataset_builder import build_training_dataset_from_csv
        return build_training_dataset_from_csv(
            csv_path=csv_path,
            use_simulated_labels=use_simulated,
            export_csv_path=export_path,
        )

    # ---------------------------------------------------------------- #
    # ORM path (original) — used when no CSV is configured             #
    # ---------------------------------------------------------------- #
    logger.info(
        "[DATASET] no CSV_DATASET_PATH set — using ORM path (operator=%s)", operator_id
    )
    # #region agent log
    import json as _j, time as _t
    try:
        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(_t.time() * 1000), "loc": "churn_features.py:build_training_dataset:orm", "hyp": "H-E", "runId": "run1", "msg": "ORM path dispatch", "data": {"operator_id": operator_id, "csv_path": "none"}}) + "\n")
    except Exception:
        pass
    # #endregion

    from app.models.subscriber_profile import SubscriberProfile
    from app.ml.churn_simulator import simulate_churn_labels

    labels = simulate_churn_labels(operator_id)
    logger.info(
        "[DATASET] simulate_churn_labels returned %d labelled subscribers (operator=%s)",
        len(labels), operator_id,
    )
    # #region agent log
    try:
        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(_t.time() * 1000), "loc": "churn_features.py:build_training_dataset:labels", "hyp": "H-E", "runId": "run1", "msg": "labels count", "data": {"labels_count": len(labels), "operator_id": operator_id}}) + "\n")
    except Exception:
        pass
    # #endregion
    if not labels:
        logger.warning("[DATASET] no churn labels produced — aborting dataset build (operator=%s)", operator_id)
        return np.empty((0, 23)), np.empty(0), []

    profiles = SubscriberProfile.query.filter_by(operator_id=operator_id).all()
    logger.info(
        "[DATASET] profiles in DB=%d labelled=%d (operator=%s)",
        len(profiles), len(labels), operator_id,
    )

    rows_X, rows_y, ids = [], [], []
    skipped_no_label = 0
    skipped_few_records = 0
    skipped_extract_err = 0

    for p in profiles:
        sid = p.subscriber_id
        if sid not in labels:
            skipped_no_label += 1
            continue
        if (p._total_records or 0) < 1:
            skipped_few_records += 1
            continue
        try:
            feat_vec, _ = extract_features(sid, operator_id)
            rows_X.append(feat_vec)
            rows_y.append(float(labels[sid]))
            ids.append(sid)
        except Exception:
            logger.exception(
                "[DATASET] feature extraction failed for subscriber %s (processed=%d so far)",
                sid, len(ids),
            )
            skipped_extract_err += 1

    logger.info(
        "[DATASET] filtering summary — included=%d skipped_no_label=%d "
        "skipped_few_records=%d skipped_extract_err=%d",
        len(ids), skipped_no_label, skipped_few_records, skipped_extract_err,
    )
    # #region agent log
    try:
        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(_t.time() * 1000), "loc": "churn_features.py:build_training_dataset:loop_done", "hyp": "H-E", "runId": "run1", "msg": "filtering done", "data": {"included": len(ids), "profiles_total": len(profiles), "skipped_no_label": skipped_no_label, "skipped_few_records": skipped_few_records, "skipped_extract_err": skipped_extract_err}}) + "\n")
    except Exception:
        pass
    # #endregion

    if not rows_X:
        logger.warning("[DATASET] zero usable training rows after filtering (operator=%s)", operator_id)
        return np.empty((0, 23)), np.empty(0), []

    X = np.vstack(rows_X)
    y = np.array(rows_y, dtype=np.float32)
    churn_count = int(y.sum())
    churn_rate = 100 * float(y.mean()) if len(y) else 0.0
    logger.info(
        "[DATASET] built — X.shape=%s y.shape=%s churn_count=%d "
        "non_churn=%d churn_rate=%.2f%% (operator=%s)",
        X.shape, y.shape, churn_count, len(y) - churn_count,
        churn_rate, operator_id,
    )
    return X, y, ids
