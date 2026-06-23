"""
time_series_features — generic time-series feature engineering transformer.

Generated features:
  Lag features      : lag_1, lag_7, lag_14, lag_30  (configurable)
  Rolling statistics: rolling_mean_7, rolling_std_7, rolling_mean_30, ...
  Differencing      : diff_1, diff_7
  Exponential WMA   : ewm_span_7, ewm_span_30
  Calendar parts    : day_of_week, day_of_month, month, quarter, is_weekend
  Time index        : t (integer index for linear trend)

All NaNs produced by lagging/rolling are forward-filled then zero-filled
so the output DataFrame has no missing values.
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np
import pandas as pd

from app.forecasting.feature_engineering.base_transformer import BaseTransformer

logger = logging.getLogger(__name__)


class TimeSeriesFeatures(BaseTransformer):
    """
    Derives lag, rolling, differencing, EWM, and calendar features
    from a univariate time-series column inside a DataFrame.

    Args:
        target_col:      Name of the numeric column to derive features from.
        date_col:        Name of the datetime column (used for calendar features).
        lags:            List of lag periods (days). Defaults to [1, 7, 14, 30].
        rolling_windows: List of rolling window sizes. Defaults to [7, 14, 30].
        ewm_spans:       List of EWM span values. Defaults to [7, 30].
        add_calendar:    Whether to add calendar-based features. Defaults to True.
    """

    name = "time_series_features"

    def __init__(
        self,
        target_col: str,
        date_col: str = "ds",
        lags: Optional[list[int]] = None,
        rolling_windows: Optional[list[int]] = None,
        ewm_spans: Optional[list[int]] = None,
        add_calendar: bool = True,
    ) -> None:
        self.target_col = target_col
        self.date_col = date_col
        self.lags = lags or [1, 7, 14, 30]
        self.rolling_windows = rolling_windows or [7, 14, 30]
        self.ewm_spans = ewm_spans or [7, 30]
        self.add_calendar = add_calendar
        self._fitted = False
        self._feature_names: list[str] = []

    # ------------------------------------------------------------------ #
    # BaseTransformer interface                                            #
    # ------------------------------------------------------------------ #

    def fit(self, df: pd.DataFrame) -> "TimeSeriesFeatures":
        self._validate_columns(df)
        self._feature_names = self._compute_feature_names()
        self._fitted = True
        logger.debug(
            "[TimeSeriesFeatures] fitted — target=%s date=%s features=%d",
            self.target_col, self.date_col, len(self._feature_names),
        )
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        self._require_fitted()
        self._validate_columns(df)

        out = df.copy()
        series = out[self.target_col]

        # --- Lag features ---
        for lag in self.lags:
            out[f"lag_{lag}"] = series.shift(lag)

        # --- Rolling statistics ---
        for window in self.rolling_windows:
            out[f"rolling_mean_{window}"] = series.shift(1).rolling(window, min_periods=1).mean()
            out[f"rolling_std_{window}"] = series.shift(1).rolling(window, min_periods=1).std().fillna(0)

        # --- Differencing ---
        for lag in [1, 7]:
            if lag in self.lags or lag <= max(self.lags, default=1):
                out[f"diff_{lag}"] = series.diff(lag)

        # --- Exponential weighted mean ---
        for span in self.ewm_spans:
            out[f"ewm_span_{span}"] = series.shift(1).ewm(span=span, min_periods=1).mean()

        # --- Calendar features ---
        if self.add_calendar and self.date_col in out.columns:
            dt = pd.to_datetime(out[self.date_col])
            out["day_of_week"] = dt.dt.dayofweek.astype(float)
            out["day_of_month"] = dt.dt.day.astype(float)
            out["month"] = dt.dt.month.astype(float)
            out["quarter"] = dt.dt.quarter.astype(float)
            out["is_weekend"] = (dt.dt.dayofweek >= 5).astype(float)

        # --- Linear time index ---
        out["t"] = np.arange(len(out), dtype=float)

        # Fill NaNs produced by lags/rolling
        out = out.ffill().fillna(0)

        logger.debug(
            "[TimeSeriesFeatures] transform complete — rows=%d cols_added=%d",
            len(out), len(self._feature_names),
        )
        return out

    def get_feature_names(self) -> list[str]:
        self._require_fitted()
        return list(self._feature_names)

    def is_fitted(self) -> bool:
        return self._fitted

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _validate_columns(self, df: pd.DataFrame) -> None:
        missing = [c for c in [self.target_col] if c not in df.columns]
        if missing:
            raise ValueError(
                f"TimeSeriesFeatures: missing required columns {missing} in DataFrame."
            )

    def _compute_feature_names(self) -> list[str]:
        names: list[str] = []
        for lag in self.lags:
            names.append(f"lag_{lag}")
        for window in self.rolling_windows:
            names += [f"rolling_mean_{window}", f"rolling_std_{window}"]
        for lag in [1, 7]:
            if lag <= max(self.lags, default=1):
                names.append(f"diff_{lag}")
        for span in self.ewm_spans:
            names.append(f"ewm_span_{span}")
        if self.add_calendar:
            names += ["day_of_week", "day_of_month", "month", "quarter", "is_weekend"]
        names.append("t")
        return names
