"""
congestion/features — Feature engineering for tower congestion forecasting.

Derives a 23-feature vector from the network_metrics table for a given tower.

Feature groups:
  [0–3]   Time context        — hour, day_of_week, is_weekend, is_peak_hour
  [4–8]   Live telemetry      — active_users, throughput, latency, packet_loss, utilization
  [9–13]  Lag utilization     — util at t-1h, t-2h, t-3h, t-6h, t-12h
  [14–18] Rolling statistics  — mean/std over 1h and 3h, mean 6h
  [19–22] Trend slopes        — util_trend_3h, latency_trend_3h, users_trend_1h, throughput_trend_1h

Utilization (0–100 %) is derived from:
    util = 0.6 * (active_connections / CAPACITY_ESTIMATE * 100)
         + 0.4 * (data_throughput_mbps  / MAX_THROUGHPUT_MBPS * 100)
    clamped to [0, 100].

Congestion label (for training):
    label = 1  if util > CONGESTION_THRESHOLD_PCT else 0
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# ── Capacity assumptions (adjust per operator / tower class) ──────────── #
CAPACITY_ESTIMATE = 1000       # max active_connections → 100 % user load
MAX_THROUGHPUT_MBPS = 200.0    # max data_throughput_mbps → 100 % BW load
CONGESTION_THRESHOLD_PCT = 80.0  # ≥ 80 % → congested

FEATURE_NAMES: list[str] = [
    # Time context (4)
    "hour_of_day",
    "day_of_week",
    "is_weekend",
    "is_peak_hour",
    # Live telemetry (5)
    "active_users",
    "throughput_mbps",
    "latency_ms",
    "packet_loss_pct",
    "utilization_pct",
    # Lag utilization (5)
    "util_lag_1h",
    "util_lag_2h",
    "util_lag_3h",
    "util_lag_6h",
    "util_lag_12h",
    # Rolling statistics (5)
    "util_rolling_mean_1h",
    "util_rolling_std_1h",
    "util_rolling_mean_3h",
    "util_rolling_std_3h",
    "util_rolling_mean_6h",
    # Trend slopes (4)
    "util_trend_3h",
    "latency_trend_3h",
    "users_trend_1h",
    "throughput_trend_1h",
]

assert len(FEATURE_NAMES) == 23, f"Expected 23 features, got {len(FEATURE_NAMES)}"


# ── Utility helpers ────────────────────────────────────────────────────── #

def compute_utilization(active_connections: float, throughput_mbps: float) -> float:
    """Derive 0–100 % utilization from active users and throughput."""
    user_load = min(100.0, (active_connections / CAPACITY_ESTIMATE) * 100.0)
    bw_load = min(100.0, (throughput_mbps / MAX_THROUGHPUT_MBPS) * 100.0)
    return round(0.6 * user_load + 0.4 * bw_load, 4)


def congestion_probability_from_utilization(util_pct: float) -> float:
    """Sigmoid mapping: 0.5 at 70 %, ~0.88 at 85 %, ~0.12 at 55 %."""
    import math
    scale = 12.0
    return round(1.0 / (1.0 + math.exp(-(util_pct - 70.0) / scale)), 4)


def _is_peak_hour(dt: datetime) -> float:
    h = dt.hour
    return float((7 <= h <= 9) or (18 <= h <= 21))


def _linear_slope(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x = list(range(n))
    xm = (n - 1) / 2.0
    ym = sum(values) / n
    num = sum((x[i] - xm) * (values[i] - ym) for i in range(n))
    den = sum((x[i] - xm) ** 2 for i in range(n))
    return num / den if den else 0.0


# ── Historical series builder ──────────────────────────────────────────── #

def get_utilization_series(
    tower_id: str,
    operator_id: str = "default",
    hours: int = 24,
) -> list[dict]:
    """
    Fetch recent network_metrics rows for a tower, compute utilization per row.

    Returns list of dicts sorted by timestamp ascending:
        [{ts: datetime, util: float, active_users: int, throughput: float,
          latency: float, packet_loss: float}]
    """
    from app.models.network_metric import NetworkMetric

    cutoff = datetime.utcnow() - timedelta(hours=hours)
    rows = (
        NetworkMetric.query
        .filter(
            NetworkMetric.cell_tower_id == tower_id,
            NetworkMetric.operator_id == operator_id,
            NetworkMetric.timestamp >= cutoff,
        )
        .order_by(NetworkMetric.timestamp.asc())
        .all()
    )

    result = []
    for r in rows:
        util = compute_utilization(
            float(r.active_connections or 0),
            float(r.data_throughput_mbps or 0),
        )
        result.append({
            "ts": r.timestamp,
            "util": util,
            "active_users": float(r.active_connections or 0),
            "throughput": float(r.data_throughput_mbps or 0),
            "latency": float(r.avg_latency_ms or 0),
            "packet_loss": float(r.dropped_call_rate or 0) * 100.0,
        })
    return result


# ── Live single-point feature extraction ──────────────────────────────── #

def extract_live_features(
    tower_id: str,
    operator_id: str = "default",
) -> tuple[np.ndarray, dict]:
    """
    Build the 23-feature vector for one tower from the latest network_metrics row
    plus historical context windows.

    Returns:
        (feature_array shape (23,), raw_values dict)
    """
    now = datetime.utcnow()
    series = get_utilization_series(tower_id, operator_id, hours=13)

    if not series:
        vec = np.zeros(23, dtype=np.float32)
        raw: dict = {name: 0.0 for name in FEATURE_NAMES}
        raw["hour_of_day"] = float(now.hour)
        raw["day_of_week"] = float(now.weekday())
        raw["is_weekend"] = float(now.weekday() >= 5)
        raw["is_peak_hour"] = _is_peak_hour(now)
        vec[:] = [raw[n] for n in FEATURE_NAMES]
        return vec.astype(np.float32), raw

    latest = series[-1]
    ts = latest["ts"] if latest["ts"] else now

    utils = [s["util"] for s in series]
    lats = [s["latency"] for s in series]
    users = [s["active_users"] for s in series]
    throughputs = [s["throughput"] for s in series]

    # Lag features: find the row closest to t-1h, t-2h, etc.
    def _lag(h: int) -> float:
        target = ts - timedelta(hours=h)
        closest = min(series, key=lambda s: abs((s["ts"] - target).total_seconds()))
        return closest["util"]

    # Rolling stats over last N entries (approximate 1h = ~6 entries at 10-min intervals)
    def _tail(vals: list[float], n: int) -> list[float]:
        return vals[-n:] if len(vals) >= n else vals

    t1h = _tail(utils, 6)   # ~last 1h
    t3h = _tail(utils, 18)  # ~last 3h
    t6h = _tail(utils, 36)  # ~last 6h

    raw = {
        # Time context
        "hour_of_day": float(ts.hour),
        "day_of_week": float(ts.weekday()),
        "is_weekend": float(ts.weekday() >= 5),
        "is_peak_hour": _is_peak_hour(ts),
        # Live telemetry
        "active_users": latest["active_users"],
        "throughput_mbps": latest["throughput"],
        "latency_ms": latest["latency"],
        "packet_loss_pct": latest["packet_loss"],
        "utilization_pct": latest["util"],
        # Lags
        "util_lag_1h":  _lag(1),
        "util_lag_2h":  _lag(2),
        "util_lag_3h":  _lag(3),
        "util_lag_6h":  _lag(6),
        "util_lag_12h": _lag(12),
        # Rolling stats
        "util_rolling_mean_1h": float(np.mean(t1h)) if t1h else 0.0,
        "util_rolling_std_1h":  float(np.std(t1h))  if t1h else 0.0,
        "util_rolling_mean_3h": float(np.mean(t3h)) if t3h else 0.0,
        "util_rolling_std_3h":  float(np.std(t3h))  if t3h else 0.0,
        "util_rolling_mean_6h": float(np.mean(t6h)) if t6h else 0.0,
        # Trend slopes
        "util_trend_3h":       _linear_slope(_tail(utils, 18)),
        "latency_trend_3h":    _linear_slope(_tail(lats, 18)),
        "users_trend_1h":      _linear_slope(_tail(users, 6)),
        "throughput_trend_1h": _linear_slope(_tail(throughputs, 6)),
    }

    vec = np.array([raw[n] for n in FEATURE_NAMES], dtype=np.float32)
    vec = np.nan_to_num(vec, nan=0.0, posinf=0.0, neginf=0.0)
    return vec, raw


# ── Training dataset builder ───────────────────────────────────────────── #

def build_feature_matrix(
    tower_id: str,
    operator_id: str = "default",
    hours: int = 168,              # 7 days default
    horizon_steps: int = 6,        # predict 1h ahead (6 × 10-min rows)
) -> tuple[np.ndarray, np.ndarray, list[datetime]]:
    """
    Build (X, y, timestamps) for supervised training on one tower.

    y  = utilization at t + horizon_steps (the target to predict)
    X  = 23-feature vector at time t
    timestamps = list of t values (length == len(X))

    Rows with missing lag windows are dropped (min_history = 12 * 12 + 1 = 73 rows).
    Returns empty arrays if insufficient history.
    """
    series = get_utilization_series(tower_id, operator_id, hours=hours)

    MIN_ROWS = 73  # need at least ~12h of history for 12h lag
    if len(series) < MIN_ROWS + horizon_steps:
        logger.warning(
            "[CONGESTION] build_feature_matrix: insufficient history "
            "tower=%s rows=%d (need %d)",
            tower_id, len(series), MIN_ROWS + horizon_steps,
        )
        return np.empty((0, 23)), np.empty(0), []

    utils = [s["util"] for s in series]
    lats = [s["latency"] for s in series]
    users = [s["active_users"] for s in series]
    throughputs = [s["throughput"] for s in series]
    times = [s["ts"] for s in series]

    rows_X, rows_y, row_ts = [], [], []

    for i in range(MIN_ROWS, len(series) - horizon_steps):
        ts = times[i]
        latest = series[i]

        t1h = utils[max(0, i - 6):i]
        t3h = utils[max(0, i - 18):i]
        t6h = utils[max(0, i - 36):i]
        lat3h = lats[max(0, i - 18):i]
        usr1h = users[max(0, i - 6):i]
        thr1h = throughputs[max(0, i - 6):i]

        def _lag(steps: int) -> float:
            idx = i - steps
            return utils[idx] if idx >= 0 else 0.0

        raw = {
            "hour_of_day": float(ts.hour),
            "day_of_week": float(ts.weekday()),
            "is_weekend": float(ts.weekday() >= 5),
            "is_peak_hour": _is_peak_hour(ts),
            "active_users": latest["active_users"],
            "throughput_mbps": latest["throughput"],
            "latency_ms": latest["latency"],
            "packet_loss_pct": latest["packet_loss"],
            "utilization_pct": latest["util"],
            "util_lag_1h":  _lag(6),
            "util_lag_2h":  _lag(12),
            "util_lag_3h":  _lag(18),
            "util_lag_6h":  _lag(36),
            "util_lag_12h": _lag(72),
            "util_rolling_mean_1h": float(np.mean(t1h)) if t1h else 0.0,
            "util_rolling_std_1h":  float(np.std(t1h))  if t1h else 0.0,
            "util_rolling_mean_3h": float(np.mean(t3h)) if t3h else 0.0,
            "util_rolling_std_3h":  float(np.std(t3h))  if t3h else 0.0,
            "util_rolling_mean_6h": float(np.mean(t6h)) if t6h else 0.0,
            "util_trend_3h":       _linear_slope(t3h),
            "latency_trend_3h":    _linear_slope(lat3h),
            "users_trend_1h":      _linear_slope(usr1h),
            "throughput_trend_1h": _linear_slope(thr1h),
        }

        x_vec = np.array([raw[n] for n in FEATURE_NAMES], dtype=np.float32)
        x_vec = np.nan_to_num(x_vec, nan=0.0, posinf=0.0, neginf=0.0)
        y_val = utils[i + horizon_steps]

        rows_X.append(x_vec)
        rows_y.append(y_val)
        row_ts.append(ts)

    if not rows_X:
        return np.empty((0, 23)), np.empty(0), []

    X = np.vstack(rows_X)
    y = np.array(rows_y, dtype=np.float32)
    logger.info(
        "[CONGESTION] build_feature_matrix tower=%s X.shape=%s "
        "y.mean=%.1f%% y.max=%.1f%% congested=%.1f%%",
        tower_id, X.shape, y.mean(), y.max(),
        100.0 * (y >= CONGESTION_THRESHOLD_PCT).mean(),
    )
    return X, y, row_ts


def build_global_feature_matrix(
    tower_ids: list[str],
    operator_id: str = "default",
    hours: int = 168,
    horizon_steps: int = 6,
) -> tuple[np.ndarray, np.ndarray, list[str], list[datetime]]:
    """
    Collect training data from multiple towers for the global XGBoost model.

    Returns (X, y, tower_id_labels, timestamps).
    """
    all_X, all_y, all_towers, all_ts = [], [], [], []

    for tid in tower_ids:
        X, y, ts = build_feature_matrix(tid, operator_id, hours=hours,
                                        horizon_steps=horizon_steps)
        if len(X) == 0:
            continue
        all_X.append(X)
        all_y.append(y)
        all_towers.extend([tid] * len(X))
        all_ts.extend(ts)

    if not all_X:
        return np.empty((0, 23)), np.empty(0), [], []

    X_out = np.vstack(all_X)
    y_out = np.concatenate(all_y)
    logger.info(
        "[CONGESTION] global matrix: towers=%d X.shape=%s "
        "y.mean=%.1f%% congested_pct=%.1f%%",
        len(tower_ids), X_out.shape, y_out.mean(),
        100.0 * (y_out >= CONGESTION_THRESHOLD_PCT).mean(),
    )
    return X_out, y_out, all_towers, all_ts
