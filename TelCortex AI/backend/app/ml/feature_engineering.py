"""
feature_engineering — pandas-based telecom feature engineering for churn prediction.

Produces a per-subscriber features DataFrame from four raw input DataFrames:
    cdr_df          CDR records (calls, SMS, data sessions)
    subscriber_df   Subscriber account metadata
    complaints_df   Complaint / alert records
    network_df      Cell-tower network metrics

Output features (8):
    average_signal_strength   dBm — mean signal over lookback window
    dropped_call_rate         0–1  — fraction of CDRs with status dropped/failed
    total_usage_minutes       float — sum of call duration in minutes
    data_usage_trend          float — relative change in data consumption (7d vs prior 7d)
    complaint_count           int   — alerts raised for this subscriber in the window
    recharge_frequency        int   — active CDR days (proxy for recharge activity)
    recharge_delay            float — max gap in days between consecutive CDR events
    arpu                      float — average revenue per user (monthly normalised)

Design:
    - Pure pandas — no Flask, SQLAlchemy, or app-context dependencies.
    - Each feature has its own public function returning pd.Series indexed by subscriber_id.
    - build_subscriber_features() is the single entry point for callers.
    - All NaN / missing values are filled with documented defaults before returning.
    - Structured logging throughout with [FEATURE_ENG] prefix.

Usage:
    from app.ml.feature_engineering import build_subscriber_features
    features_df = build_subscriber_features(cdr_df, subscriber_df, complaints_df, network_df)
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ #
# Todo: fe-constants                                                   #
# Constants — feature registry and per-feature missing-value defaults  #
# ------------------------------------------------------------------ #

FEATURE_NAMES: list[str] = [
    "average_signal_strength",
    "dropped_call_rate",
    "total_usage_minutes",
    "data_usage_trend",
    "complaint_count",
    "recharge_frequency",
    "recharge_delay",
    "arpu",
]

FEATURE_DEFAULTS: dict[str, float] = {
    "average_signal_strength": -70.0,   # dBm — typical weak-but-connected signal
    "dropped_call_rate": 0.0,           # no drops is the baseline
    "total_usage_minutes": 0.0,
    "data_usage_trend": 0.0,            # neutral trend
    "complaint_count": 0.0,             # no complaints
    "recharge_frequency": 0.0,          # no activity
    "recharge_delay": 30.0,             # will be overridden with lookback_days at runtime
    "arpu": 0.0,
}

# CDR statuses that count as a dropped / failed call
_DROP_STATUSES: frozenset[str] = frozenset({"dropped", "failed"})

# ------------------------------------------------------------------ #
# Todo: fe-helpers                                                     #
# Internal helpers                                                     #
# ------------------------------------------------------------------ #


def _filter_window(
    df: pd.DataFrame,
    date_col: str,
    reference_date: datetime,
    days: int,
) -> pd.DataFrame:
    """
    Return rows of df whose date_col falls within [reference_date - days, reference_date].

    Rows with unparseable or null dates are silently excluded.
    The date_col is coerced to UTC-naive datetime if needed.
    """
    if df.empty or date_col not in df.columns:
        return df.iloc[:0]  # empty frame with same schema

    col = pd.to_datetime(df[date_col], errors="coerce", utc=False)
    # Drop timezone info for consistent comparison
    if col.dt.tz is not None:
        col = col.dt.tz_localize(None)

    cutoff = reference_date - timedelta(days=days)
    mask = col.notna() & (col >= cutoff) & (col <= reference_date)
    return df.loc[mask].copy()


def _safe_div(
    numerator: pd.Series,
    denominator: pd.Series,
    fill: float = 0.0,
) -> pd.Series:
    """
    Element-wise division that replaces zero-denominator results with fill.

    Both series must share the same index.
    """
    result = numerator.div(denominator.replace(0, np.nan)).fillna(fill)
    return result


def _coerce_numeric(df: pd.DataFrame, col: str, default: float = 0.0) -> pd.Series:
    """Return numeric Series for col, filling non-numeric values with default."""
    if col not in df.columns:
        return pd.Series(default, index=df.index, dtype=float)
    return pd.to_numeric(df[col], errors="coerce").fillna(default)


def _require_col(df: pd.DataFrame, col: str, df_name: str) -> None:
    """Raise ValueError if a required column is absent."""
    if col not in df.columns:
        raise ValueError(f"[FEATURE_ENG] {df_name} is missing required column '{col}'")


# ------------------------------------------------------------------ #
# Todo: fe-signal                                                      #
# compute_signal_strength                                              #
# ------------------------------------------------------------------ #


def compute_signal_strength(
    cdr_df: pd.DataFrame,
    network_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
) -> pd.Series:
    """
    Compute per-subscriber mean signal strength (dBm).

    Strategy:
        1. Use CDR.signal_strength directly where available (not null, not zero).
        2. For CDRs without a valid signal reading, look up the tower's rolling average
           from network_df (avg_signal_strength keyed on cell_tower_id).
        3. Take the mean of all imputed signal values per subscriber.
        4. Fill remaining nulls with FEATURE_DEFAULTS["average_signal_strength"].

    Args:
        cdr_df:         CDR DataFrame; must contain 'subscriber_id'.
        network_df:     Network metrics DataFrame; must contain 'cell_tower_id'.
        reference_date: Upper bound for CDR date filter (unused here — caller pre-filters).

    Returns:
        pd.Series indexed by subscriber_id, name='average_signal_strength'.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_signal_strength: cdr_df is empty")
        return pd.Series(dtype=float, name="average_signal_strength")

    df = cdr_df.copy()
    sig_col = _coerce_numeric(df, "signal_strength", default=np.nan)

    # Build tower → avg_signal_strength lookup from network_df
    tower_avg: dict[str, float] = {}
    if not network_df.empty and "cell_tower_id" in network_df.columns and "avg_signal_strength" in network_df.columns:
        tower_avg = (
            network_df
            .groupby("cell_tower_id")["avg_signal_strength"]
            .mean()
            .dropna()
            .to_dict()
        )

    # Impute missing / zero signal values from tower lookup
    if tower_avg and "cell_tower_id" in df.columns:
        tower_series = df["cell_tower_id"].map(tower_avg)
        missing_mask = sig_col.isna() | (sig_col == 0.0)
        sig_col = sig_col.where(~missing_mask, other=tower_series)

    df["_signal"] = sig_col
    result = (
        df.groupby("subscriber_id")["_signal"]
        .mean()
        .fillna(FEATURE_DEFAULTS["average_signal_strength"])
        .rename("average_signal_strength")
    )
    logger.debug(
        "[FEATURE_ENG] compute_signal_strength: %d subscribers, mean=%.2f dBm",
        len(result), result.mean() if len(result) else 0,
    )
    return result


# ------------------------------------------------------------------ #
# Todo: fe-drop-usage                                                  #
# compute_dropped_call_rate, compute_total_usage_minutes               #
# ------------------------------------------------------------------ #


def compute_dropped_call_rate(cdr_df: pd.DataFrame) -> pd.Series:
    """
    Compute per-subscriber dropped-call rate: dropped_or_failed / total_cdrs.

    Args:
        cdr_df: CDR DataFrame; must contain 'subscriber_id'. Optional: 'status'.

    Returns:
        pd.Series indexed by subscriber_id, name='dropped_call_rate', range [0, 1].
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_dropped_call_rate: cdr_df is empty")
        return pd.Series(dtype=float, name="dropped_call_rate")

    total = cdr_df.groupby("subscriber_id").size().rename("total")

    if "status" not in cdr_df.columns:
        logger.warning(
            "[FEATURE_ENG] compute_dropped_call_rate: 'status' column absent — returning 0.0"
        )
        return (total * 0.0).rename("dropped_call_rate")

    drop_mask = cdr_df["status"].isin(_DROP_STATUSES)
    dropped = (
        cdr_df[drop_mask]
        .groupby("subscriber_id")
        .size()
        .rename("dropped")
        .reindex(total.index, fill_value=0)
    )

    result = _safe_div(dropped.astype(float), total.astype(float), fill=0.0).rename("dropped_call_rate")
    logger.debug(
        "[FEATURE_ENG] compute_dropped_call_rate: %d subscribers, mean_rate=%.4f",
        len(result), result.mean() if len(result) else 0,
    )
    return result


def compute_total_usage_minutes(cdr_df: pd.DataFrame) -> pd.Series:
    """
    Compute total call duration in minutes per subscriber.

    Args:
        cdr_df: CDR DataFrame; must contain 'subscriber_id'. Optional: 'duration_seconds'.

    Returns:
        pd.Series indexed by subscriber_id, name='total_usage_minutes'.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_total_usage_minutes: cdr_df is empty")
        return pd.Series(dtype=float, name="total_usage_minutes")

    if "duration_seconds" not in cdr_df.columns:
        logger.warning(
            "[FEATURE_ENG] compute_total_usage_minutes: 'duration_seconds' absent — returning 0.0"
        )
        return cdr_df.groupby("subscriber_id").size().mul(0.0).rename("total_usage_minutes")

    dur = _coerce_numeric(cdr_df, "duration_seconds", default=0.0)
    result = (
        cdr_df.assign(_dur=dur)
        .groupby("subscriber_id")["_dur"]
        .sum()
        .div(60.0)
        .rename("total_usage_minutes")
    )
    logger.debug(
        "[FEATURE_ENG] compute_total_usage_minutes: %d subscribers, mean_minutes=%.1f",
        len(result), result.mean() if len(result) else 0,
    )
    return result


# ------------------------------------------------------------------ #
# Todo: fe-trend-complaint                                             #
# compute_data_usage_trend, compute_complaint_count                    #
# ------------------------------------------------------------------ #


def compute_data_usage_trend(
    cdr_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
) -> pd.Series:
    """
    Compute relative data usage trend: (last_7d - prior_7d) / max(prior_7d, 1.0).

    Positive values indicate increasing data consumption; negative indicates decline.
    CDRs must already be filtered to the lookback window before calling this function.

    Args:
        cdr_df:         CDR DataFrame; must contain 'subscriber_id' and 'created_at'.
        reference_date: Reference date for the 7-day boundaries. Defaults to now (UTC).

    Returns:
        pd.Series indexed by subscriber_id, name='data_usage_trend'.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_data_usage_trend: cdr_df is empty")
        return pd.Series(dtype=float, name="data_usage_trend")

    ref = reference_date or datetime.utcnow()
    seven_days_ago = ref - timedelta(days=7)
    fourteen_days_ago = ref - timedelta(days=14)

    dates = pd.to_datetime(cdr_df["created_at"], errors="coerce", utc=False)
    if dates.dt.tz is not None:
        dates = dates.dt.tz_localize(None)

    data_mb = _coerce_numeric(cdr_df, "data_usage_mb", default=0.0)
    df = cdr_df.assign(_ts=dates, _data=data_mb)

    recent_mask = (df["_ts"] >= seven_days_ago) & (df["_ts"] <= ref)
    prior_mask = (df["_ts"] >= fourteen_days_ago) & (df["_ts"] < seven_days_ago)

    recent_sum = (
        df[recent_mask]
        .groupby("subscriber_id")["_data"]
        .sum()
        .rename("recent")
    )
    prior_sum = (
        df[prior_mask]
        .groupby("subscriber_id")["_data"]
        .sum()
        .rename("prior")
    )

    # Align on union of subscriber IDs
    all_subs = cdr_df["subscriber_id"].unique()
    recent_sum = recent_sum.reindex(all_subs, fill_value=0.0)
    prior_sum = prior_sum.reindex(all_subs, fill_value=0.0)

    result = _safe_div(
        (recent_sum - prior_sum).rename("num"),
        prior_sum.clip(lower=1.0),
        fill=0.0,
    ).rename("data_usage_trend")

    logger.debug(
        "[FEATURE_ENG] compute_data_usage_trend: %d subscribers, mean_trend=%.4f",
        len(result), result.mean() if len(result) else 0,
    )
    return result


def compute_complaint_count(
    complaints_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
    lookback_days: int = 30,
) -> pd.Series:
    """
    Count complaints per subscriber within the lookback window.

    Args:
        complaints_df: Alerts/complaints DataFrame; must contain 'subscriber_id', 'created_at'.
        reference_date: Upper bound. Defaults to now (UTC).
        lookback_days:  Window size in days.

    Returns:
        pd.Series indexed by subscriber_id, name='complaint_count', dtype float.
    """
    if complaints_df.empty:
        logger.debug("[FEATURE_ENG] compute_complaint_count: complaints_df is empty")
        return pd.Series(dtype=float, name="complaint_count")

    ref = reference_date or datetime.utcnow()
    windowed = _filter_window(complaints_df, "created_at", ref, lookback_days)

    if windowed.empty:
        logger.debug(
            "[FEATURE_ENG] compute_complaint_count: no complaints in window "
            "(lookback=%dd, ref=%s)", lookback_days, ref.date()
        )
        return pd.Series(dtype=float, name="complaint_count")

    result = (
        windowed.groupby("subscriber_id")
        .size()
        .astype(float)
        .rename("complaint_count")
    )
    logger.debug(
        "[FEATURE_ENG] compute_complaint_count: %d subscribers with complaints, total=%d",
        len(result), int(result.sum()),
    )
    return result


# ------------------------------------------------------------------ #
# Todo: fe-recharge                                                    #
# compute_recharge_frequency, compute_recharge_delay                   #
# ------------------------------------------------------------------ #


def compute_recharge_frequency(
    cdr_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
    lookback_days: int = 30,
) -> pd.Series:
    """
    Count distinct active CDR days per subscriber within the lookback window.

    Each day the subscriber has at least one CDR event counts as one "recharge day".
    This is a proxy for how often a subscriber recharges / maintains activity.

    Args:
        cdr_df:        CDR DataFrame; must contain 'subscriber_id', 'created_at'.
        reference_date: Upper bound. Defaults to now (UTC).
        lookback_days:  Window size in days.

    Returns:
        pd.Series indexed by subscriber_id, name='recharge_frequency', dtype float.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_recharge_frequency: cdr_df is empty")
        return pd.Series(dtype=float, name="recharge_frequency")

    ref = reference_date or datetime.utcnow()
    windowed = _filter_window(cdr_df, "created_at", ref, lookback_days)

    if windowed.empty:
        return pd.Series(dtype=float, name="recharge_frequency")

    dates_col = pd.to_datetime(windowed["created_at"], errors="coerce", utc=False)
    if dates_col.dt.tz is not None:
        dates_col = dates_col.dt.tz_localize(None)

    result = (
        windowed.assign(_date=dates_col.dt.date)
        .dropna(subset=["_date"])
        .groupby("subscriber_id")["_date"]
        .nunique()
        .astype(float)
        .rename("recharge_frequency")
    )
    logger.debug(
        "[FEATURE_ENG] compute_recharge_frequency: %d subscribers, mean_active_days=%.1f",
        len(result), result.mean() if len(result) else 0,
    )
    return result


def compute_recharge_delay(
    cdr_df: pd.DataFrame,
    subscriber_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
) -> pd.Series:
    """
    Compute the maximum gap in days between consecutive CDR events per subscriber.

    A large gap indicates extended inactivity — a strong churn signal.

    Fallback hierarchy:
        1. If ≥ 2 CDRs: max inter-event gap in days.
        2. If 1 CDR and subscriber_df has last_seen: days since last_seen.
        3. Otherwise: FEATURE_DEFAULTS["recharge_delay"] (set by caller to lookback_days).

    Args:
        cdr_df:        CDR DataFrame; must contain 'subscriber_id', 'created_at'.
        subscriber_df: Subscriber metadata; optional 'last_seen' column used for fallback.
        reference_date: Reference "now". Defaults to UTC now.

    Returns:
        pd.Series indexed by subscriber_id, name='recharge_delay', unit=days.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_recharge_delay: cdr_df is empty")
        return pd.Series(dtype=float, name="recharge_delay")

    ref = reference_date or datetime.utcnow()

    dates_col = pd.to_datetime(cdr_df["created_at"], errors="coerce", utc=False)
    if dates_col.dt.tz is not None:
        dates_col = dates_col.dt.tz_localize(None)

    df = cdr_df.assign(_ts=dates_col).dropna(subset=["_ts"]).copy()

    # Compute max gap per subscriber using sorted timestamps
    def _max_gap_days(timestamps: pd.Series) -> float:
        sorted_ts = timestamps.sort_values()
        if len(sorted_ts) < 2:
            return np.nan
        gaps = sorted_ts.diff().dropna().dt.total_seconds() / 86400.0
        return float(gaps.max())

    result = (
        df.groupby("subscriber_id")["_ts"]
        .apply(_max_gap_days)
        .rename("recharge_delay")
    )

    # Fallback for subscribers with < 2 CDRs: use days_since_last_seen
    needs_fallback = result[result.isna()].index
    if len(needs_fallback) > 0 and not subscriber_df.empty and "last_seen" in subscriber_df.columns:
        sub_df = subscriber_df.set_index("subscriber_id") if "subscriber_id" in subscriber_df.columns else subscriber_df
        last_seen_col = pd.to_datetime(sub_df.get("last_seen", pd.Series(dtype="datetime64[ns]")), errors="coerce", utc=False)
        if last_seen_col.dt.tz is not None:
            last_seen_col = last_seen_col.dt.tz_localize(None)

        for sid in needs_fallback:
            if sid in last_seen_col.index and pd.notna(last_seen_col.loc[sid]):
                days_gap = (ref - last_seen_col.loc[sid]).total_seconds() / 86400.0
                result.loc[sid] = max(0.0, days_gap)

    logger.debug(
        "[FEATURE_ENG] compute_recharge_delay: %d subscribers computed, "
        "%d still null (will use default)",
        len(result), int(result.isna().sum()),
    )
    return result


# ------------------------------------------------------------------ #
# Todo: fe-arpu                                                        #
# compute_arpu                                                         #
# ------------------------------------------------------------------ #


def compute_arpu(
    cdr_df: pd.DataFrame,
    subscriber_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
    lookback_days: int = 30,
) -> pd.Series:
    """
    Compute Average Revenue Per User, normalised to a 30-day month.

    Formula:
        arpu = sum(billing_amount in window) / (account_age_days / 30.0)

    account_age_days is derived from subscriber_df.created_at. If not available,
    lookback_days is used as the denominator period to produce a windowed ARPU.

    Args:
        cdr_df:        CDR DataFrame; must contain 'subscriber_id'. Optional: 'billing_amount'.
        subscriber_df: Subscriber metadata; optional 'created_at' for account age.
        reference_date: Reference date for account age calculation. Defaults to UTC now.
        lookback_days:  Fallback period if account_age is unavailable.

    Returns:
        pd.Series indexed by subscriber_id, name='arpu'.
    """
    if cdr_df.empty:
        logger.debug("[FEATURE_ENG] compute_arpu: cdr_df is empty")
        return pd.Series(dtype=float, name="arpu")

    ref = reference_date or datetime.utcnow()

    billing = _coerce_numeric(cdr_df, "billing_amount", default=0.0)
    total_revenue = (
        cdr_df.assign(_bill=billing)
        .groupby("subscriber_id")["_bill"]
        .sum()
        .rename("revenue")
    )

    # Build account_age_days lookup from subscriber_df
    account_age: dict[str, float] = {}
    if not subscriber_df.empty and "subscriber_id" in subscriber_df.columns and "created_at" in subscriber_df.columns:
        created = pd.to_datetime(subscriber_df["created_at"], errors="coerce", utc=False)
        if created.dt.tz is not None:
            created = created.dt.tz_localize(None)
        ages = ((ref - created).dt.total_seconds() / 86400.0).clip(lower=1.0)
        account_age = dict(zip(subscriber_df["subscriber_id"], ages))

    # Build age Series aligned to revenue index
    age_series = total_revenue.index.map(
        lambda sid: account_age.get(sid, float(max(lookback_days, 1)))
    )
    age_series = pd.Series(age_series, index=total_revenue.index, dtype=float).clip(lower=1.0)

    # arpu = revenue / (age_days / 30)
    normalised_age = age_series / 30.0
    result = _safe_div(total_revenue, normalised_age, fill=0.0).rename("arpu")

    logger.debug(
        "[FEATURE_ENG] compute_arpu: %d subscribers, mean_arpu=%.4f",
        len(result), result.mean() if len(result) else 0,
    )
    return result


# ------------------------------------------------------------------ #
# Todo: fe-build                                                       #
# build_subscriber_features — main entry point                         #
# ------------------------------------------------------------------ #


def build_subscriber_features(
    cdr_df: pd.DataFrame,
    subscriber_df: pd.DataFrame,
    complaints_df: pd.DataFrame,
    network_df: pd.DataFrame,
    operator_id: str = "default",
    lookback_days: int = 30,
    reference_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Build a per-subscriber feature DataFrame from raw telecom DataFrames.

    Steps:
        1. Validate required columns and coerce date columns.
        2. Filter all DataFrames to operator_id (when column present).
        3. Filter CDRs to the lookback_days window ending at reference_date.
        4. Compute all 8 features independently.
        5. Concatenate into a single DataFrame, reindex to the full subscriber universe.
        6. Fill NaNs with FEATURE_DEFAULTS (recharge_delay default = lookback_days).
        7. Cast all feature columns to float64.
        8. Append record_count column (total CDRs per subscriber in window).
        9. Log shape, per-feature stats, and null counts.

    Args:
        cdr_df:         CDR records. Required columns: subscriber_id, created_at.
        subscriber_df:  Subscriber account data. Required columns: subscriber_id.
        complaints_df:  Complaint / alert records. Required columns: subscriber_id, created_at.
        network_df:     Cell-tower metrics. Required columns: cell_tower_id.
        operator_id:    Tenant scope. Filters on 'operator_id' column when present.
        lookback_days:  Number of days to look back from reference_date.
        reference_date: Upper bound for all time filters. Defaults to UTC now.

    Returns:
        pd.DataFrame indexed by subscriber_id with columns:
            average_signal_strength, dropped_call_rate, total_usage_minutes,
            data_usage_trend, complaint_count, recharge_frequency,
            recharge_delay, arpu, record_count

    Raises:
        ValueError: If cdr_df or subscriber_df is missing a required column.
    """
    ref = reference_date or datetime.utcnow()

    logger.info(
        "[FEATURE_ENG] build_subscriber_features starting — "
        "operator=%s lookback_days=%d reference_date=%s",
        operator_id, lookback_days, ref.strftime("%Y-%m-%d"),
    )

    # ---- Step 1: Validate required columns ----
    _require_col(cdr_df, "subscriber_id", "cdr_df")
    _require_col(cdr_df, "created_at", "cdr_df")
    _require_col(subscriber_df, "subscriber_id", "subscriber_df")

    # Defensive copy; work only on copies throughout
    cdr = cdr_df.copy()
    subs = subscriber_df.copy()
    comps = complaints_df.copy() if not complaints_df.empty else pd.DataFrame(columns=["subscriber_id", "created_at"])
    net = network_df.copy() if not network_df.empty else pd.DataFrame(columns=["cell_tower_id"])

    # ---- Step 2: Operator filtering ----
    def _filter_operator(df: pd.DataFrame) -> pd.DataFrame:
        if "operator_id" in df.columns:
            return df[df["operator_id"] == operator_id].copy()
        return df

    cdr = _filter_operator(cdr)
    subs = _filter_operator(subs)
    comps = _filter_operator(comps)
    net = _filter_operator(net)

    logger.info(
        "[FEATURE_ENG] after operator filter — cdr=%d subs=%d comps=%d net=%d",
        len(cdr), len(subs), len(comps), len(net),
    )

    # ---- Step 3: Time-window filtering on CDRs ----
    cdr_windowed = _filter_window(cdr, "created_at", ref, lookback_days)

    logger.info(
        "[FEATURE_ENG] CDR window [-%dd to %s]: %d / %d records retained",
        lookback_days, ref.strftime("%Y-%m-%d"),
        len(cdr_windowed), len(cdr),
    )

    if cdr_windowed.empty:
        logger.warning(
            "[FEATURE_ENG] no CDR records in window — "
            "returning empty features DataFrame (operator=%s)", operator_id,
        )
        return pd.DataFrame(columns=FEATURE_NAMES + ["record_count"])

    # ---- Step 4: Compute all 8 features ----
    logger.info("[FEATURE_ENG] computing features for %d unique subscribers",
                cdr_windowed["subscriber_id"].nunique())

    f_signal = compute_signal_strength(cdr_windowed, net, ref)
    f_drop_rate = compute_dropped_call_rate(cdr_windowed)
    f_usage_min = compute_total_usage_minutes(cdr_windowed)
    f_data_trend = compute_data_usage_trend(cdr_windowed, ref)
    f_complaints = compute_complaint_count(comps, ref, lookback_days)
    f_recharge_freq = compute_recharge_frequency(cdr_windowed, ref, lookback_days)
    f_recharge_delay = compute_recharge_delay(cdr_windowed, subs, ref)
    f_arpu = compute_arpu(cdr_windowed, subs, ref, lookback_days)

    # Record count per subscriber in window (diagnostic column)
    record_count = cdr_windowed.groupby("subscriber_id").size().rename("record_count").astype(float)

    # ---- Step 5: Assemble into single DataFrame ----
    # Union of all subscriber IDs across all sources
    all_subscriber_ids = sorted(
        set(cdr_windowed["subscriber_id"].dropna().unique())
        | set(subs["subscriber_id"].dropna().unique())
    )

    feature_parts = {
        "average_signal_strength": f_signal,
        "dropped_call_rate": f_drop_rate,
        "total_usage_minutes": f_usage_min,
        "data_usage_trend": f_data_trend,
        "complaint_count": f_complaints,
        "recharge_frequency": f_recharge_freq,
        "recharge_delay": f_recharge_delay,
        "arpu": f_arpu,
        "record_count": record_count,
    }

    result = pd.DataFrame(index=pd.Index(all_subscriber_ids, name="subscriber_id"))
    for col_name, series in feature_parts.items():
        result[col_name] = series.reindex(result.index)

    # ---- Step 6: Fill NaNs with per-feature defaults ----
    fill_values = {**FEATURE_DEFAULTS, "record_count": 0.0}
    # recharge_delay default is lookback_days, not the module-level 30
    fill_values["recharge_delay"] = float(lookback_days)
    result = result.fillna(fill_values)

    # ---- Step 7: Cast all columns to float64 ----
    result = result.astype(float)

    # ---- Step 8: Validate — assert no NaNs remain ----
    null_counts = result.isnull().sum()
    if null_counts.any():
        logger.warning(
            "[FEATURE_ENG] NaN values remain after fill: %s",
            null_counts[null_counts > 0].to_dict(),
        )
    else:
        logger.debug("[FEATURE_ENG] no NaN values in output — all filled correctly")

    # ---- Step 9: Log summary stats ----
    logger.info(
        "[FEATURE_ENG] build complete — shape=%s subscribers=%d",
        result.shape, len(result),
    )
    for feat in FEATURE_NAMES:
        col = result[feat]
        logger.info(
            "[FEATURE_ENG]   %-30s  min=%8.3f  mean=%8.3f  max=%8.3f  nulls=%d",
            feat, col.min(), col.mean(), col.max(), int(col.isna().sum()),
        )

    return result
