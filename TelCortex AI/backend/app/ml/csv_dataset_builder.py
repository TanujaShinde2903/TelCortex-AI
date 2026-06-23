"""
csv_dataset_builder — CSV-based training dataset builder for churn prediction.

Replaces the ORM-based data source (subscriber_profiles + cdr_records queries)
with a historical telecom CDR CSV file (telco_india_demo.csv) for training.

The output conforms to the same (X, y, subscriber_ids) contract as the ORM
path in churn_features.build_training_dataset(), so churn_scoring_service
requires no changes.

Expected CSV columns:
    caller_number, callee_number, call_type, duration_seconds,
    start_time, end_time, cell_tower_id, signal_strength,
    call_quality_score, data_usage_mb, billing_amount,
    is_international, status, imsi, imei

Public API:
    load_and_validate_csv(csv_path)              → pd.DataFrame
    aggregate_subscriber_features(cdr_df, ref)   → pd.DataFrame
    build_training_dataset_from_csv(...)         → (X, y, subscriber_ids)

No Flask / SQLAlchemy imports — pure pandas + numpy.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ #
# Required and optional CSV columns                                    #
# ------------------------------------------------------------------ #

_REQUIRED_COLS: list[str] = [
    "caller_number",
    "start_time",
    "status",
]

_NUMERIC_COLS: list[str] = [
    "duration_seconds",
    "signal_strength",
    "call_quality_score",
    "data_usage_mb",
    "billing_amount",
]

_DROP_STATUSES: frozenset[str] = frozenset({"dropped", "failed"})


# ------------------------------------------------------------------ #
# load_and_validate_csv                                                #
# ------------------------------------------------------------------ #

def load_and_validate_csv(csv_path: str) -> pd.DataFrame:
    """
    Load and validate the CDR CSV file.

    Performs:
        - File existence check
        - Required column presence validation
        - Missing value audit (logged per column)
        - start_time coercion to datetime
        - Numeric column coercion with NaN fill (0.0)
        - is_international coercion to bool
        - Dataset statistics logging

    Args:
        csv_path: Absolute or relative path to the CDR CSV file.

    Returns:
        Cleaned pd.DataFrame ready for aggregation.

    Raises:
        FileNotFoundError: If csv_path does not exist.
        ValueError: If any required column is missing.
    """
    path = Path(csv_path)
    if not path.is_absolute():
        # Resolve relative paths from the backend directory
        backend_dir = Path(__file__).resolve().parent.parent.parent
        path = backend_dir / csv_path

    if not path.exists():
        raise FileNotFoundError(
            f"[CSV_BUILDER] CSV file not found: {path}\n"
            f"Set CSV_DATASET_PATH to an existing file relative to the backend/ directory."
        )

    logger.info("[CSV_BUILDER] loading CSV — path=%s", path)
    df = pd.read_csv(path, low_memory=False)

    logger.info(
        "[CSV_BUILDER] loaded — rows=%d columns=%d path=%s",
        len(df), len(df.columns), path.name,
    )

    # --- Required column validation ---
    missing_required = [c for c in _REQUIRED_COLS if c not in df.columns]
    if missing_required:
        raise ValueError(
            f"[CSV_BUILDER] Missing required columns: {missing_required}. "
            f"Found: {list(df.columns)}"
        )

    # --- Missing value audit ---
    null_counts = df.isnull().sum()
    cols_with_nulls = null_counts[null_counts > 0]
    if not cols_with_nulls.empty:
        logger.info(
            "[CSV_BUILDER] missing values per column:\n%s",
            cols_with_nulls.to_string(),
        )
    else:
        logger.info("[CSV_BUILDER] no missing values detected")

    # --- start_time coercion ---
    df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce", utc=False)
    bad_dates = df["start_time"].isna().sum()
    if bad_dates:
        logger.warning(
            "[CSV_BUILDER] %d rows have unparseable start_time — dropping", bad_dates
        )
        df = df.dropna(subset=["start_time"]).copy()

    # --- Numeric column coercion ---
    for col in _NUMERIC_COLS:
        if col in df.columns:
            original_nulls = df[col].isna().sum()
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
            if original_nulls:
                logger.debug(
                    "[CSV_BUILDER] filled %d NaNs in '%s' with 0.0",
                    original_nulls, col,
                )

    # --- is_international coercion ---
    if "is_international" in df.columns:
        # Accept: True/False strings, 1/0, yes/no
        df["is_international"] = (
            df["is_international"]
            .astype(str)
            .str.lower()
            .isin({"true", "1", "yes"})
        )

    # --- Dataset statistics ---
    n_subscribers = df["caller_number"].nunique()
    date_range = (
        df["start_time"].min().strftime("%Y-%m-%d"),
        df["start_time"].max().strftime("%Y-%m-%d"),
    )
    logger.info(
        "[CSV_BUILDER] dataset stats — rows=%d unique_subscribers=%d "
        "date_range=%s to %s",
        len(df), n_subscribers, date_range[0], date_range[1],
    )

    for col in _NUMERIC_COLS:
        if col in df.columns:
            s = df[col]
            logger.info(
                "[CSV_BUILDER]   %-25s  min=%8.2f  mean=%8.2f  max=%8.2f",
                col, s.min(), s.mean(), s.max(),
            )

    status_dist = df["status"].value_counts().to_dict() if "status" in df.columns else {}
    if status_dist:
        logger.info("[CSV_BUILDER] status distribution: %s", status_dist)

    return df


# ------------------------------------------------------------------ #
# aggregate_subscriber_features                                        #
# ------------------------------------------------------------------ #

def _linear_slope_series(values: list[float]) -> float:
    """Linear regression slope over equally-spaced points."""
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return num / den if den else 0.0


def aggregate_subscriber_features(
    cdr_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Aggregate CDR records to one feature row per subscriber.

    Maps to the same 23 FEATURE_NAMES used by the ORM-based extract_features().
    Features not derivable from CDR data alone are set to 0.0.

    Args:
        cdr_df:         Validated CDR DataFrame from load_and_validate_csv().
        reference_date: Upper reference timestamp for recency calculations.
                        Defaults to max(start_time) in the dataset.

    Returns:
        pd.DataFrame indexed by subscriber_id with columns matching FEATURE_NAMES.
    """
    from app.ml.churn_features import FEATURE_NAMES

    if cdr_df.empty:
        logger.warning("[CSV_BUILDER] aggregate_subscriber_features: empty input")
        return pd.DataFrame(columns=FEATURE_NAMES)

    ref = reference_date or cdr_df["start_time"].max()
    if pd.isna(ref):
        ref = datetime.utcnow()

    seven_days_ago = ref - timedelta(days=7)
    fourteen_days_ago = ref - timedelta(days=14)

    logger.info(
        "[CSV_BUILDER] aggregating features — subscribers=%d reference_date=%s",
        cdr_df["caller_number"].nunique(),
        ref.strftime("%Y-%m-%d") if hasattr(ref, "strftime") else str(ref),
    )

    grouped = cdr_df.groupby("caller_number")

    # ---------------------------------------------------------------- #
    # Per-subscriber aggregation                                        #
    # ---------------------------------------------------------------- #
    rows: list[dict] = []

    for subscriber_id, grp in grouped:
        grp = grp.sort_values("start_time")

        total = len(grp)
        call_type_col = grp.get("call_type", pd.Series(dtype=str)) if "call_type" in grp.columns else pd.Series(dtype=str)
        total_calls = int((call_type_col == "voice").sum()) if "call_type" in grp.columns else total
        total_sms = int((call_type_col == "sms").sum()) if "call_type" in grp.columns else 0
        total_data_sessions = int((call_type_col == "data").sum()) if "call_type" in grp.columns else 0

        avg_call_duration = float(grp["duration_seconds"].mean()) if "duration_seconds" in grp.columns else 0.0
        avg_billing_amount = float(grp["billing_amount"].mean()) if "billing_amount" in grp.columns else 0.0
        avg_quality_score = float(grp["call_quality_score"].mean()) if "call_quality_score" in grp.columns else 0.0
        avg_signal_strength = float(grp["signal_strength"].mean()) if "signal_strength" in grp.columns else -70.0

        # dropped_call_ratio
        if "status" in grp.columns:
            dropped_count = int(grp["status"].isin(_DROP_STATUSES).sum())
            dropped_call_ratio = dropped_count / total if total else 0.0
        else:
            dropped_call_ratio = 0.0

        # international_call_ratio
        if "is_international" in grp.columns:
            intl_count = int(grp["is_international"].astype(bool).sum())
            international_call_ratio = intl_count / total if total else 0.0
        else:
            international_call_ratio = 0.0

        # days_since_last_activity
        last_ts = grp["start_time"].max()
        first_ts = grp["start_time"].min()
        days_since_last_activity = float((ref - last_ts).days) if pd.notna(last_ts) else 30.0
        account_age_days = float(max(1, (last_ts - first_ts).days)) if pd.notna(first_ts) and pd.notna(last_ts) else 1.0

        # arpu — monthly normalised revenue
        total_billing = float(grp["billing_amount"].sum()) if "billing_amount" in grp.columns else 0.0
        arpu = total_billing / (account_age_days / 30.0) if account_age_days > 0 else 0.0

        # usage_trend_30d — call count trend (last 7d vs prior 7d)
        recent_mask = grp["start_time"] >= seven_days_ago
        prior_mask = (grp["start_time"] >= fourteen_days_ago) & (grp["start_time"] < seven_days_ago)
        recent_calls = int(recent_mask.sum())
        prior_calls = int(prior_mask.sum())
        usage_trend_30d = (recent_calls - prior_calls) / max(prior_calls, 1)

        # data_usage_trend_30d — MB trend
        if "data_usage_mb" in grp.columns:
            data_recent = float(grp.loc[recent_mask, "data_usage_mb"].sum())
            data_prior = float(grp.loc[prior_mask, "data_usage_mb"].sum())
            data_usage_trend_30d = (data_recent - data_prior) / max(data_prior, 1.0)
        else:
            data_usage_trend_30d = 0.0

        # recharge_delay_days — max inter-CDR gap
        times = grp["start_time"].dropna().sort_values()
        if len(times) >= 2:
            gaps = [
                (times.iloc[i + 1] - times.iloc[i]).total_seconds() / 86400.0
                for i in range(len(times) - 1)
            ]
            recharge_delay_days = float(max(gaps))
        else:
            recharge_delay_days = float((ref - last_ts).days) if pd.notna(last_ts) else 30.0

        # call_drop_trend_7d — drop ratio change recent vs prior 7d
        if "status" in grp.columns:
            recent_drops = int(grp.loc[recent_mask, "status"].isin(_DROP_STATUSES).sum())
            prior_drops = int(grp.loc[prior_mask, "status"].isin(_DROP_STATUSES).sum())
            call_drop_trend_7d = (recent_drops - prior_drops) / max(prior_drops, 1)
        else:
            call_drop_trend_7d = 0.0

        # quality_trend_slope — linear slope of call quality over time
        if "call_quality_score" in grp.columns:
            quality_vals = grp["call_quality_score"].tolist()
            quality_trend_slope = _linear_slope_series(quality_vals)
        else:
            quality_trend_slope = 0.0

        # signal_trend_slope — linear slope of signal strength over time
        if "signal_strength" in grp.columns:
            signal_vals = grp["signal_strength"].tolist()
            signal_trend_slope = _linear_slope_series(signal_vals)
        else:
            signal_trend_slope = 0.0

        rows.append({
            "subscriber_id": str(subscriber_id),
            # Profile-derived (13)
            "total_calls": float(total_calls),
            "total_sms": float(total_sms),
            "total_data_sessions": float(total_data_sessions),
            "avg_call_duration": avg_call_duration,
            "avg_billing_amount": avg_billing_amount,
            "avg_quality_score": avg_quality_score,
            "avg_signal_strength": avg_signal_strength,
            "dropped_call_ratio": dropped_call_ratio,
            "international_call_ratio": international_call_ratio,
            "risk_score_avg": 0.0,        # not in CSV — set to neutral
            "anomaly_count": 0.0,         # not in CSV — set to neutral
            "days_since_last_activity": days_since_last_activity,
            "account_age_days": account_age_days,
            # CDR-derived (10)
            "usage_trend_30d": float(usage_trend_30d),
            "data_usage_trend_30d": float(data_usage_trend_30d),
            "complaint_count_30d": 0.0,   # not in CSV — alert-derived
            "recharge_delay_days": recharge_delay_days,
            "arpu": arpu,
            "recent_churn_risk_avg_7d": 0.0,  # not in CSV
            "recent_qos_risk_avg_7d": 0.0,    # not in CSV
            "quality_trend_slope": quality_trend_slope,
            "signal_trend_slope": signal_trend_slope,
            "call_drop_trend_7d": float(call_drop_trend_7d),
        })

    agg_df = pd.DataFrame(rows).set_index("subscriber_id")

    # Replace any residual NaN/Inf
    agg_df = agg_df.replace([np.inf, -np.inf], 0.0).fillna(0.0)

    logger.info(
        "[CSV_BUILDER] aggregation complete — subscribers=%d features=%d",
        len(agg_df), len(agg_df.columns),
    )
    for feat in FEATURE_NAMES:
        col = agg_df[feat] if feat in agg_df.columns else pd.Series([0.0])
        logger.info(
            "[CSV_BUILDER]   %-35s  min=%8.3f  mean=%8.3f  max=%8.3f",
            feat, float(col.min()), float(col.mean()), float(col.max()),
        )

    return agg_df


# ------------------------------------------------------------------ #
# build_training_dataset_from_csv                                      #
# ------------------------------------------------------------------ #

def build_training_dataset_from_csv(
    csv_path: str,
    use_simulated_labels: bool = True,
    export_csv_path: Optional[str] = None,
    reference_date: Optional[datetime] = None,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """
    Full CSV-based training dataset build pipeline.

    Stages:
        1. Load and validate CSV (load_and_validate_csv)
        2. Aggregate to subscriber-level features (aggregate_subscriber_features)
        3. Generate churn labels
           - True:  simulate_churn_labels_from_df() in churn_simulator.py
           - False: read 'churn_label' column from agg_df (real CRM labels)
        4. Align features and labels
        5. Optionally export training_dataset.csv
        6. Return (X, y, subscriber_ids) matching the ORM path contract

    Args:
        csv_path:              Path to the source CDR CSV.
        use_simulated_labels:  If True, simulate churn labels; else use CSV column.
        export_csv_path:       If set, write training_dataset.csv here.
        reference_date:        Override reference "now" for time-window features.

    Returns:
        X:               np.ndarray shape (n, 23), dtype float32
        y:               np.ndarray shape (n,), dtype float32, values 0.0 or 1.0
        subscriber_ids:  list of str

    Raises:
        FileNotFoundError: propagated from load_and_validate_csv.
        ValueError:        propagated from load_and_validate_csv or on label mismatch.
    """
    import time
    from app.ml.churn_features import FEATURE_NAMES

    t_start = time.time()
    logger.info(
        "[CSV_BUILDER] build_training_dataset_from_csv — csv=%s "
        "use_simulated_labels=%s export=%s",
        csv_path, use_simulated_labels, export_csv_path or "disabled",
    )

    # --- Stage 1: Load ---
    cdr_df = load_and_validate_csv(csv_path)
    logger.info(
        "[CSV_BUILDER] dataset loaded — rows=%d unique_subscribers=%d",
        len(cdr_df), cdr_df["caller_number"].nunique(),
    )

    # --- Stage 2: Aggregate ---
    agg_df = aggregate_subscriber_features(cdr_df, reference_date)
    if agg_df.empty:
        logger.warning("[CSV_BUILDER] aggregation produced empty DataFrame — aborting")
        return np.empty((0, 23), dtype=np.float32), np.empty(0, dtype=np.float32), []

    # --- Stage 3: Generate labels ---
    if use_simulated_labels:
        from app.ml.churn_simulator import simulate_churn_labels_from_df
        labels = simulate_churn_labels_from_df(agg_df)
        logger.info(
            "[CSV_BUILDER] label generation — method=simulated subscribers=%d",
            len(labels),
        )
    else:
        if "churn_label" not in agg_df.columns and "churn_label" not in cdr_df.columns:
            raise ValueError(
                "[CSV_BUILDER] USE_SIMULATED_CHURN_LABELS=false but no 'churn_label' "
                "column found. Add real CRM labels or set USE_SIMULATED_CHURN_LABELS=true."
            )
        # Use the churn_label column already in agg_df (pre-aggregated) or fall back to
        # the first value per subscriber from cdr_df
        if "churn_label" in agg_df.columns:
            labels = {sid: int(v) for sid, v in agg_df["churn_label"].items()}
        else:
            label_map = (
                cdr_df.groupby("caller_number")["churn_label"].first().to_dict()
            )
            labels = {str(k): int(v) for k, v in label_map.items()}
        logger.info(
            "[CSV_BUILDER] label generation — method=csv_column subscribers=%d",
            len(labels),
        )

    # --- Stage 4: Align features and labels ---
    common_ids = [sid for sid in agg_df.index if sid in labels]
    if not common_ids:
        logger.warning("[CSV_BUILDER] no subscribers have both features and labels — aborting")
        return np.empty((0, 23), dtype=np.float32), np.empty(0, dtype=np.float32), []

    feat_matrix = agg_df.loc[common_ids, FEATURE_NAMES].values.astype(np.float32)
    # Replace any residual NaN/Inf
    feat_matrix = np.nan_to_num(feat_matrix, nan=0.0, posinf=0.0, neginf=0.0)
    label_vec = np.array([float(labels[sid]) for sid in common_ids], dtype=np.float32)

    churn_count = int(label_vec.sum())
    churn_rate = 100 * float(label_vec.mean()) if len(label_vec) else 0.0
    logger.info(
        "[CSV_BUILDER] training dataset ready — X.shape=%s y.shape=%s "
        "churn=%d non_churn=%d churn_rate=%.2f%%",
        feat_matrix.shape, label_vec.shape,
        churn_count, len(label_vec) - churn_count, churn_rate,
    )
    logger.info("[CSV_BUILDER] feature names: %s", FEATURE_NAMES)

    # --- Stage 5: Export training_dataset.csv ---
    if export_csv_path:
        _export_training_dataset(
            agg_df=agg_df,
            common_ids=common_ids,
            labels=labels,
            feature_names=FEATURE_NAMES,
            export_path=export_csv_path,
        )

    logger.info(
        "[CSV_BUILDER] pipeline complete — elapsed=%.1fs", time.time() - t_start
    )
    return feat_matrix, label_vec, list(common_ids)


# ------------------------------------------------------------------ #
# Export helper                                                        #
# ------------------------------------------------------------------ #

def _export_training_dataset(
    agg_df: pd.DataFrame,
    common_ids: list[str],
    labels: dict[str, int],
    feature_names: list[str],
    export_path: str,
) -> None:
    """Write training_dataset.csv: all features + churn_label column."""
    try:
        out = agg_df.loc[common_ids, feature_names].copy()
        out["churn_label"] = [labels[sid] for sid in common_ids]
        out.index.name = "subscriber_id"

        export = Path(export_path)
        if not export.is_absolute():
            backend_dir = Path(__file__).resolve().parent.parent.parent
            export = backend_dir / export_path

        export.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(export)

        logger.info(
            "[CSV_BUILDER] training_dataset.csv exported — path=%s rows=%d columns=%d",
            export, len(out), len(out.columns),
        )
    except Exception:
        logger.exception(
            "[CSV_BUILDER] failed to export training_dataset.csv to '%s'", export_path
        )
