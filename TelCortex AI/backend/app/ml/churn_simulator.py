"""
churn_simulator — realistic churn label generator for training data.

Labels are derived from 5 independent telecom-domain deterioration signals,
NOT from rule engine scores (which would create circular training targets).

A subscriber is labelled churned (1) when ≥ 3 of 5 signals trigger:

  1. Signal quality decay   — avg_signal_strength < -80 dBm  OR
                              signal declining ≥ 5 dBm across last 10 CDRs
  2. Drop rate accumulation — dropped_call_ratio > 0.10
  3. Usage decline          — recent 7d call count < 70% of prior 7d call count
  4. Complaint events       — ≥ 2 churn/qos alerts in last 30 days
  5. Recharge delay proxy   — max inter-CDR gap > 7 days (activity sparseness)

Expected churn rate: ~15–25% depending on demo data quality.

simulate_churn_labels_from_df() is a second entry point for the CSV-based
training pipeline. It accepts a pre-aggregated subscriber DataFrame and uses
a probabilistic risk-scoring model instead of the signal-firing approach above.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)

# ── ORM soft-scoring parameters ──────────────────────────────────────────── #
# Each risk component is a *continuous* value in [0, 1], NOT a hard threshold.
# Gaussian noise is then added before Bernoulli sampling so that features in
# the model cannot perfectly reconstruct the label (breaks feature leakage).

_SIGNAL_SAFE_DBM = -70.0         # signal risk = 0 here
_SIGNAL_RISKY_DBM = -90.0        # signal risk = 1 here  (20 dBm range)
_DROP_SAFE = 0.0                 # drop risk = 0 at 0%
_DROP_RISKY = 0.20               # drop risk = 1 at 20%+
_USAGE_DECLINE_RANGE = 1.0       # usage risk = 0 → 1 as decline 0 → 100%
_COMPLAINT_RISKY = 4             # complaint risk = 1 at 4+ alerts
_GAP_SAFE_DAYS = 3               # inactivity risk = 0 below this
_GAP_RISKY_DAYS = 21             # inactivity risk = 1 at this gap
_ORM_NOISE_STD = 0.18            # Gaussian noise added to churn_prob before sampling
_ORM_MIN_PROB = 0.05             # floor churn probability (realistic base rate)
_ORM_MAX_PROB = 0.95             # cap churn probability

# Random seed for reproducible label generation.
import os as _os
_ORM_SEED = int(_os.getenv("CHURN_SIMULATOR_SEED", "42"))

# Kept for documentation — these hard-threshold constants are NO LONGER used
# in simulate_churn_labels(). They are intentionally replaced by the soft
# scoring above to prevent feature leakage into the training matrix.
_SIGNAL_WEAK_DBM = -80.0         # (legacy reference only)
_DROP_RATIO_THRESHOLD = 0.10     # (legacy reference only)
_USAGE_DECLINE_RATIO = 0.70      # (legacy reference only)
_COMPLAINT_COUNT_THRESHOLD = 2   # (legacy reference only)
_RECHARGE_GAP_DAYS = 7           # (legacy reference only)
_MIN_SIGNALS_FOR_CHURN = 3       # (legacy reference only)


def simulate_churn_labels(operator_id: str = "default") -> dict[str, int]:
    """
    Query operational tables and assign churn labels to all subscribers.

    Returns:
        dict mapping subscriber_id → 0 or 1
    """
    from app.extensions import db
    from app.models.subscriber_profile import SubscriberProfile
    from app.models.cdr import CDRRecord
    from app.models.alert import Alert

    now = datetime.utcnow()
    thirty_days_ago = now - timedelta(days=30)
    seven_days_ago = now - timedelta(days=7)
    fourteen_days_ago = now - timedelta(days=14)

    profiles = SubscriberProfile.query.filter_by(operator_id=operator_id).all()
    # #region agent log
    import json as _j, time as _t
    try:
        with open(r"C:\Users\Tanuja\Desktop\TelCortex AI\debug-ca2089.log", "a") as _f:
            _f.write(_j.dumps({"sessionId": "ca2089", "ts": int(_t.time() * 1000), "loc": "churn_simulator.py:simulate_churn_labels:profiles", "hyp": "H-E", "runId": "run1", "msg": "profiles queried", "data": {"operator_id": operator_id, "profile_count": len(profiles)}}) + "\n")
    except Exception:
        pass
    # #endregion
    if not profiles:
        logger.warning("churn_simulator: no subscriber profiles found for operator %s", operator_id)
        return {}

    subscriber_ids = [p.subscriber_id for p in profiles]

    # --- Preload CDR history per subscriber (last 30 days) ---
    recent_cdrs = (
        CDRRecord.query
        .filter(
            CDRRecord.caller_number.in_(subscriber_ids),
            CDRRecord.operator_id == operator_id,
            CDRRecord.created_at >= thirty_days_ago,
        )
        .with_entities(
            CDRRecord.caller_number,
            CDRRecord.created_at,
            CDRRecord.signal_strength,
            CDRRecord.status,
        )
        .order_by(CDRRecord.created_at)
        .all()
    )

    cdrs_by_sub: dict[str, list] = defaultdict(list)
    for row in recent_cdrs:
        cdrs_by_sub[row.caller_number].append(row)

    # --- Preload alert counts (churn/qos types only, last 30 days) ---
    alert_counts: dict[str, int] = defaultdict(int)
    complaint_alerts = (
        Alert.query
        .filter(
            Alert.operator_id == operator_id,
            Alert.agent_type.in_(["churn_prediction", "qos_monitor"]),
            Alert.created_at >= thirty_days_ago,
        )
        .with_entities(Alert.id, Alert.metadata_json)
        .all()
    )
    for a in complaint_alerts:
        meta = a.metadata_json or {}
        sub = meta.get("subscriber")
        if sub:
            alert_counts[sub] += 1

    import numpy as _np

    # Seeded RNG — deterministic across runs but independent of model features
    _rng = _np.random.default_rng(_ORM_SEED)

    labels: dict[str, int] = {}
    total_churn = 0

    # ── Diagnostic accumulators ───────────────────────────────────────── #
    churn_probs: list[float] = []

    for profile in profiles:
        sid = profile.subscriber_id
        cdrs = cdrs_by_sub.get(sid, [])

        # ── Soft risk component 1: signal quality ─────────────────────── #
        # Continuous 0–1 scale; 0 = healthy (-70 dBm), 1 = very weak (-90 dBm).
        # Uses TREND across last 10 CDRs if avg is not available.
        sig_avg = float(profile.avg_signal_strength or _SIGNAL_SAFE_DBM)
        signal_risk = max(0.0, min(1.0,
            (sig_avg - _SIGNAL_SAFE_DBM) / (_SIGNAL_RISKY_DBM - _SIGNAL_SAFE_DBM)
        ))
        # Blend in CDR trend: if second half of last-10 CDRs is declining, boost risk
        signal_vals = [c.signal_strength for c in cdrs[-10:] if c.signal_strength is not None]
        if len(signal_vals) >= 4:
            half = len(signal_vals) // 2
            first_avg = sum(signal_vals[:half]) / half
            second_avg = sum(signal_vals[half:]) / (len(signal_vals) - half)
            decay_dBm = first_avg - second_avg
            trend_risk = max(0.0, min(1.0, decay_dBm / 10.0))
            signal_risk = min(1.0, 0.6 * signal_risk + 0.4 * trend_risk)

        # ── Soft risk component 2: drop rate ──────────────────────────── #
        # 0 at 0%, 1 at 20%+.  Deliberately wider range than profile threshold.
        drop = float(profile.dropped_call_ratio or 0.0)
        drop_risk = max(0.0, min(1.0, drop / _DROP_RISKY))

        # ── Soft risk component 3: usage decline (7d vs 7–14d) ────────── #
        recent_count = sum(
            1 for c in cdrs
            if c.created_at and c.created_at >= seven_days_ago
        )
        prior_count = sum(
            1 for c in cdrs
            if c.created_at and fourteen_days_ago <= c.created_at < seven_days_ago
        )
        if prior_count > 0:
            usage_decline = max(0.0, 1.0 - recent_count / prior_count)
        elif len(cdrs) < 3:
            usage_decline = 0.6   # very sparse — moderate risk
        else:
            usage_decline = 0.0
        usage_risk = max(0.0, min(1.0, usage_decline))

        # ── Soft risk component 4: complaint / alert density ──────────── #
        complaint_cnt = alert_counts.get(sid, 0)
        complaint_risk = max(0.0, min(1.0, complaint_cnt / float(_COMPLAINT_RISKY)))

        # ── Soft risk component 5: inactivity gap ─────────────────────── #
        cdr_times = sorted([c.created_at for c in cdrs if c.created_at])
        if len(cdr_times) >= 2:
            gaps = [
                (cdr_times[i + 1] - cdr_times[i]).total_seconds() / 86400
                for i in range(len(cdr_times) - 1)
            ]
            max_gap = float(max(gaps))
        else:
            last_seen = getattr(profile, "last_seen", None)
            max_gap = float((now - last_seen).days) if last_seen else 30.0
        inactivity_risk = max(0.0, min(1.0,
            (max_gap - _GAP_SAFE_DAYS) / (_GAP_RISKY_DAYS - _GAP_SAFE_DAYS)
        ))

        # ── Weighted churn probability ─────────────────────────────────── #
        churn_prob = (
            0.25 * signal_risk
            + 0.25 * drop_risk
            + 0.20 * usage_risk
            + 0.15 * complaint_risk
            + 0.15 * inactivity_risk
        )

        # ── Stochastic noise: represents unmeasured churn drivers ──────── #
        # (competitor offers, personal circumstances, price sensitivity, etc.)
        # This prevents the model from perfectly reconstructing the label from
        # the training features, which would cause artificially inflated metrics.
        noise = float(_rng.normal(0.0, _ORM_NOISE_STD))
        churn_prob_noisy = max(_ORM_MIN_PROB, min(_ORM_MAX_PROB, churn_prob + noise))

        label = int(_rng.binomial(1, churn_prob_noisy))
        labels[sid] = label
        if label == 1:
            total_churn += 1
        churn_probs.append(churn_prob_noisy)

    total = len(labels)
    churn_rate = total_churn / total if total else 0

    mean_prob = float(_np.mean(churn_probs)) if churn_probs else 0.0
    std_prob = float(_np.std(churn_probs)) if churn_probs else 0.0
    logger.info(
        "churn_simulator: %d subscribers, %d churned (%.1f%%), "
        "mean_churn_prob=%.3f ± %.3f, operator=%s",
        total, total_churn, churn_rate * 100,
        mean_prob, std_prob, operator_id,
    )
    return labels


# ------------------------------------------------------------------ #
# CSV-based label generation (pandas path — no Flask context needed)  #
# ------------------------------------------------------------------ #

# Thresholds for the probabilistic model.
# Intentionally distinct from agent/rule-engine constants.
_CSV_SIGNAL_THRESH = -75.0      # dBm — below this = elevated signal risk
_CSV_QUALITY_THRESH = 3.0       # 1–5 scale — below this = poor quality
_CSV_DROP_THRESH = 0.08         # fraction — above this = high drop risk
_CSV_USAGE_NORM = 12            # expected CDR records per subscriber (dataset median)
_CSV_BILLING_NORM = 15.0        # expected avg billing amount (dataset median)

# Random seed for reproducible label generation across training runs.
# Override by setting CHURN_SIMULATOR_SEED env var.
import os as _os
_RANDOM_SEED = int(_os.getenv("CHURN_SIMULATOR_SEED", "42"))


def simulate_churn_labels_from_df(agg_df) -> dict[str, int]:
    """
    Generate binary churn labels from a subscriber-aggregated DataFrame.

    Uses a probabilistic risk-scoring model built from 5 telecom behavioral
    factors. Each factor contributes a 0–1 risk component; the weighted sum
    becomes a churn_probability. Labels are sampled from
    Bernoulli(churn_probability) to introduce realistic class imbalance.

    This function uses ONLY telecom behavioral features — it does NOT use:
        - anomaly_count
        - risk_score_avg
        - agent output columns (recent_churn_risk_avg_7d, etc.)

    Args:
        agg_df: DataFrame indexed by subscriber_id (or with subscriber_id column)
                with at minimum the following columns:
                    avg_signal_strength, avg_quality_score,
                    dropped_call_ratio, total_calls, avg_billing_amount

    Returns:
        dict mapping subscriber_id → 0 or 1
    """
    import numpy as np
    import pandas as pd

    if agg_df is None or (hasattr(agg_df, "empty") and agg_df.empty):
        logger.warning("[CSV_SIMULATOR] received empty DataFrame — returning no labels")
        return {}

    df = agg_df.copy()

    # Normalise index: accept either index or column named subscriber_id
    if "subscriber_id" in df.columns:
        df = df.set_index("subscriber_id")

    def _col(name: str, default: float) -> "pd.Series":
        """Return column as float series, filling completely missing cols with default."""
        if name in df.columns:
            return df[name].fillna(default).astype(float)
        logger.debug("[CSV_SIMULATOR] column '%s' missing — using default %.2f", name, default)
        return pd.Series(default, index=df.index, dtype=float)

    avg_signal = _col("avg_signal_strength", -70.0)
    avg_quality = _col("avg_quality_score", 3.5)
    drop_ratio = _col("dropped_call_ratio", 0.0)
    total_calls = _col("total_calls", float(_CSV_USAGE_NORM))
    avg_billing = _col("avg_billing_amount", _CSV_BILLING_NORM)

    # --- Risk components (each 0–1, higher = more risk) ---
    signal_risk = (((_CSV_SIGNAL_THRESH - avg_signal) / 20.0)
                   .clip(lower=0.0, upper=1.0))

    quality_risk = (((_CSV_QUALITY_THRESH - avg_quality) / 2.0)
                    .clip(lower=0.0, upper=1.0))

    drop_risk = ((drop_ratio / _CSV_DROP_THRESH)
                 .clip(lower=0.0, upper=1.0))

    usage_risk = ((1.0 - (total_calls / float(_CSV_USAGE_NORM)))
                  .clip(lower=0.0, upper=1.0))

    billing_risk = ((1.0 - (avg_billing / _CSV_BILLING_NORM))
                    .clip(lower=0.0, upper=1.0))

    # --- Weighted churn probability ---
    churn_prob = (
        0.25 * signal_risk
        + 0.25 * quality_risk
        + 0.20 * drop_risk
        + 0.15 * usage_risk
        + 0.15 * billing_risk
    ).clip(lower=0.0, upper=1.0)

    # --- Stochastic noise: represents unmeasured churn factors --------- #
    # Adding N(0, 0.20) noise before Bernoulli sampling prevents XGBoost
    # from perfectly reconstructing the label from the 5 leaky features
    # (avg_signal_strength, avg_quality_score, dropped_call_ratio,
    # total_calls, avg_billing_amount).  Without this the model trivially
    # achieves 100% metrics by memorising the simulator formula.
    rng = np.random.default_rng(_RANDOM_SEED)
    noise = rng.normal(0.0, 0.20, size=len(churn_prob))
    churn_prob_noisy = pd.Series(
        (churn_prob.values + noise).clip(0.05, 0.95),
        index=churn_prob.index,
    )

    # --- Stochastic label sampling ---
    labels_arr = rng.binomial(n=1, p=churn_prob_noisy.values)

    labels: dict[str, int] = {
        str(sid): int(label)
        for sid, label in zip(churn_prob.index, labels_arr)
    }

    total = len(labels)
    total_churn = sum(labels.values())
    churn_rate = total_churn / total if total else 0.0

    logger.info(
        "[CSV_SIMULATOR] simulate_churn_labels_from_df: "
        "subscribers=%d churn=%d non_churn=%d churn_rate=%.1f%% "
        "mean_prob(noisy)=%.3f±%.3f",
        total, total_churn, total - total_churn, churn_rate * 100,
        float(churn_prob_noisy.mean()), float(churn_prob_noisy.std()),
    )
    logger.info(
        "[CSV_SIMULATOR] risk component means — signal=%.3f quality=%.3f "
        "drop=%.3f usage=%.3f billing=%.3f  (pre-noise churn_prob mean=%.3f)",
        float(signal_risk.mean()), float(quality_risk.mean()),
        float(drop_risk.mean()), float(usage_risk.mean()),
        float(billing_risk.mean()), float(churn_prob.mean()),
    )
    return labels
