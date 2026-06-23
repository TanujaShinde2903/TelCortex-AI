"""
telecom_features — domain-specific feature transformer for TelCortex KPI forecasting.

Derives telecom-domain signals from aggregated CDR/subscriber data:
    arpu_trend          30-day rolling ARPU delta vs prior 30 days
    data_usage_velocity 7-day data volume change rate
    drop_rate_ma        7-day moving average of call drop ratio
    recharge_gap_trend  trend in days between consecutive CDR bursts
    complaint_rate_7d   normalised alert count over last 7 days
    active_subs_ratio   active subscribers / total subscribers
    avg_quality_ma_7d   7-day moving average of call quality score
    intl_ratio_ma       7-day MA of international call ratio

These features are appended to the time-indexed DataFrame passed by FeaturePipeline.
All values are zero-safe — missing data returns 0.0 rather than NaN.

Note: This transformer performs DB queries via SQLAlchemy inside transform().
It must be called within a Flask application context.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from app.forecasting.feature_engineering.base_transformer import BaseTransformer

logger = logging.getLogger(__name__)

_FEATURE_NAMES: list[str] = [
    "arpu_trend",
    "data_usage_velocity",
    "drop_rate_ma",
    "recharge_gap_trend",
    "complaint_rate_7d",
    "active_subs_ratio",
    "avg_quality_ma_7d",
    "intl_ratio_ma",
]


class TelecomFeatures(BaseTransformer):
    """
    Appends telecom-domain aggregate features to a date-indexed DataFrame.

    Each row in the DataFrame represents one day. For each date, this
    transformer queries the CDR/subscriber tables to compute aggregate
    signals for that day within the operator's tenant.

    Args:
        operator_id: Tenant identifier used to scope all DB queries.
        date_col:    Name of the datetime column. Defaults to "ds".
        window_days: Lookback window for rolling aggregations. Defaults to 30.
    """

    name = "telecom_features"

    def __init__(
        self,
        operator_id: str = "default",
        date_col: str = "ds",
        window_days: int = 30,
    ) -> None:
        self.operator_id = operator_id
        self.date_col = date_col
        self.window_days = window_days
        self._fitted = False
        self._stats: dict = {}

    # ------------------------------------------------------------------ #
    # BaseTransformer interface                                            #
    # ------------------------------------------------------------------ #

    def fit(self, df: pd.DataFrame) -> "TelecomFeatures":
        """
        Compute operator-level baseline statistics from the training window.

        Stores normalisation anchors (subscriber count, baseline ARPU) that
        are reused during transform() to produce stable relative features.
        """
        self._validate_columns(df)
        self._stats = self._compute_baseline_stats()
        self._fitted = True
        logger.info(
            "[TelecomFeatures] fitted — operator=%s baseline_subs=%d",
            self.operator_id, self._stats.get("total_subs", 0),
        )
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Append telecom aggregate columns to df for each date row."""
        self._require_fitted()
        self._validate_columns(df)

        out = df.copy()
        feature_rows: dict[str, list[float]] = {name: [] for name in _FEATURE_NAMES}

        dates = pd.to_datetime(out[self.date_col])
        for ds in dates:
            row = self._compute_features_for_date(ds)
            for name in _FEATURE_NAMES:
                feature_rows[name].append(row.get(name, 0.0))

        for name in _FEATURE_NAMES:
            out[name] = feature_rows[name]

        logger.debug(
            "[TelecomFeatures] transform complete — rows=%d operator=%s",
            len(out), self.operator_id,
        )
        return out

    def get_feature_names(self) -> list[str]:
        return list(_FEATURE_NAMES)

    def is_fitted(self) -> bool:
        return self._fitted

    # ------------------------------------------------------------------ #
    # Internal: DB aggregation helpers                                     #
    # ------------------------------------------------------------------ #

    def _validate_columns(self, df: pd.DataFrame) -> None:
        if self.date_col not in df.columns:
            raise ValueError(
                f"TelecomFeatures: date column '{self.date_col}' not found in DataFrame."
            )

    def _compute_baseline_stats(self) -> dict:
        """Query overall operator stats for normalisation anchors."""
        try:
            from app.models.subscriber_profile import SubscriberProfile
            total = SubscriberProfile.query.filter_by(
                operator_id=self.operator_id
            ).count()
            return {"total_subs": max(total, 1)}
        except Exception:
            logger.exception(
                "[TelecomFeatures] baseline stats query failed — using defaults"
            )
            return {"total_subs": 1}

    def _compute_features_for_date(self, ds: datetime) -> dict[str, float]:
        """Compute all telecom feature values for a single date."""
        window_start = ds - timedelta(days=self.window_days)
        week_start = ds - timedelta(days=7)
        prior_window = ds - timedelta(days=self.window_days * 2)

        try:
            from app.models.cdr import CDRRecord
            from app.models.alert import Alert

            # Current-window CDRs
            cdrs = (
                CDRRecord.query
                .filter(
                    CDRRecord.operator_id == self.operator_id,
                    CDRRecord.created_at >= window_start,
                    CDRRecord.created_at < ds + timedelta(days=1),
                )
                .with_entities(
                    CDRRecord.billing_amount,
                    CDRRecord.data_usage_mb,
                    CDRRecord.status,
                    CDRRecord.call_quality_score,
                    CDRRecord.international_call,
                    CDRRecord.created_at,
                )
                .all()
            )

            # Prior-window CDRs for trend computation
            cdrs_prior = (
                CDRRecord.query
                .filter(
                    CDRRecord.operator_id == self.operator_id,
                    CDRRecord.created_at >= prior_window,
                    CDRRecord.created_at < window_start,
                )
                .with_entities(CDRRecord.billing_amount, CDRRecord.data_usage_mb)
                .all()
            )

            total_subs = self._stats.get("total_subs", 1)

            # ARPU trend
            arpu_now = sum(float(c.billing_amount or 0) for c in cdrs) / max(len(cdrs), 1)
            arpu_prior = sum(float(c.billing_amount or 0) for c in cdrs_prior) / max(len(cdrs_prior), 1)
            arpu_trend = (arpu_now - arpu_prior) / max(abs(arpu_prior), 1.0)

            # Data usage velocity
            data_recent_7d = sum(
                float(c.data_usage_mb or 0) for c in cdrs
                if c.created_at and c.created_at >= week_start
            )
            data_prior_7d = sum(
                float(c.data_usage_mb or 0) for c in cdrs
                if c.created_at and (week_start - timedelta(days=7)) <= c.created_at < week_start
            )
            data_usage_velocity = (data_recent_7d - data_prior_7d) / max(data_prior_7d, 1.0)

            # Drop rate MA (7d)
            week_cdrs = [c for c in cdrs if c.created_at and c.created_at >= week_start]
            drops = sum(1 for c in week_cdrs if c.status in ("dropped", "failed"))
            drop_rate_ma = drops / max(len(week_cdrs), 1)

            # Recharge gap trend — proxy via max inter-CDR gap in window
            cdr_times = sorted(
                c.created_at for c in cdrs if c.created_at is not None
            )
            if len(cdr_times) >= 2:
                gaps = [
                    (cdr_times[i + 1] - cdr_times[i]).total_seconds() / 86400
                    for i in range(len(cdr_times) - 1)
                ]
                recharge_gap_trend = float(np.mean(gaps))
            else:
                recharge_gap_trend = float(self.window_days)

            # Complaint rate (alerts last 7d normalised by subscriber count)
            complaints = Alert.query.filter(
                Alert.operator_id == self.operator_id,
                Alert.created_at >= week_start,
                Alert.created_at < ds + timedelta(days=1),
            ).count()
            complaint_rate_7d = complaints / total_subs

            # Active subscriber ratio (subscribers with CDR in last 30d)
            unique_callers = len({c for c in cdrs if hasattr(c, "caller_number")})
            active_subs_ratio = min(1.0, unique_callers / total_subs)

            # Avg quality MA (7d)
            quality_scores = [
                float(c.call_quality_score)
                for c in week_cdrs
                if c.call_quality_score is not None
            ]
            avg_quality_ma_7d = float(np.mean(quality_scores)) if quality_scores else 0.0

            # International call ratio MA (7d)
            intl_calls = sum(
                1 for c in week_cdrs
                if getattr(c, "international_call", False)
            )
            intl_ratio_ma = intl_calls / max(len(week_cdrs), 1)

            return {
                "arpu_trend": float(arpu_trend),
                "data_usage_velocity": float(data_usage_velocity),
                "drop_rate_ma": float(drop_rate_ma),
                "recharge_gap_trend": float(recharge_gap_trend),
                "complaint_rate_7d": float(complaint_rate_7d),
                "active_subs_ratio": float(active_subs_ratio),
                "avg_quality_ma_7d": float(avg_quality_ma_7d),
                "intl_ratio_ma": float(intl_ratio_ma),
            }

        except Exception:
            logger.exception(
                "[TelecomFeatures] feature computation failed for date=%s operator=%s",
                ds, self.operator_id,
            )
            return {name: 0.0 for name in _FEATURE_NAMES}
