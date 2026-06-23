"""
prophet_forecaster — Facebook Prophet backend for time-series forecasting.

Prophet is well-suited for KPI forecasting with:
  - Daily/weekly/yearly seasonality
  - Holiday effects
  - Automatic changepoint detection
  - Native prediction intervals (uncertainty_samples)

Input contract:
  fit(X, y): X must contain a datetime column named 'ds'; y is the target.
             X may contain additional regressors (extra columns are added
             as Prophet extra_regressors automatically).
  predict(X): X must contain column 'ds' with future dates.
  predict_with_intervals(X): returns yhat, yhat_lower, yhat_upper.

To activate: pip install prophet
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from app.forecasting.models.base_forecaster import BaseForecastModel

logger = logging.getLogger(__name__)


def _check_prophet() -> None:
    try:
        import prophet  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "prophet is not installed. Activate with: pip install prophet\n"
            "Then set FORECAST_MODEL_ALGORITHM=prophet in your environment."
        ) from exc


class ProphetForecaster(BaseForecastModel):
    """
    Facebook Prophet wrapper for TelCortex forecasting.

    Args:
        yearly_seasonality:  Enable yearly seasonality. Defaults to "auto".
        weekly_seasonality:  Enable weekly seasonality. Defaults to True.
        daily_seasonality:   Enable daily seasonality. Defaults to False.
        seasonality_mode:    "additive" or "multiplicative". Defaults to "additive".
        changepoint_prior_scale: Controls trend flexibility. Defaults to 0.05.
        interval_width:      Width of prediction interval for predict_with_intervals.
        extra_params:        Additional kwargs forwarded to Prophet constructor.
    """

    algorithm = "prophet"

    def __init__(
        self,
        yearly_seasonality: Any = "auto",
        weekly_seasonality: bool = True,
        daily_seasonality: bool = False,
        seasonality_mode: str = "additive",
        changepoint_prior_scale: float = 0.05,
        interval_width: float = 0.95,
        **extra_params,
    ) -> None:
        _check_prophet()
        self.yearly_seasonality = yearly_seasonality
        self.weekly_seasonality = weekly_seasonality
        self.daily_seasonality = daily_seasonality
        self.seasonality_mode = seasonality_mode
        self.changepoint_prior_scale = changepoint_prior_scale
        self.interval_width = interval_width
        self.extra_params = extra_params
        self._model = None
        self._extra_regressor_cols: list[str] = []
        self._ds_col: str = "ds"

    # ------------------------------------------------------------------ #
    # BaseForecastModel interface                                          #
    # ------------------------------------------------------------------ #

    def fit(self, X: pd.DataFrame, y: pd.Series) -> None:
        import time
        from prophet import Prophet

        if self._ds_col not in X.columns:
            raise ValueError(
                f"ProphetForecaster.fit() requires column '{self._ds_col}' in X."
            )

        t = time.time()
        self._extra_regressor_cols = [
            c for c in X.columns if c != self._ds_col
        ]

        self._model = Prophet(
            yearly_seasonality=self.yearly_seasonality,
            weekly_seasonality=self.weekly_seasonality,
            daily_seasonality=self.daily_seasonality,
            seasonality_mode=self.seasonality_mode,
            changepoint_prior_scale=self.changepoint_prior_scale,
            interval_width=self.interval_width,
            **self.extra_params,
        )

        for col in self._extra_regressor_cols:
            self._model.add_regressor(col)

        train_df = X[[self._ds_col] + self._extra_regressor_cols].copy()
        train_df["y"] = y.values
        train_df[self._ds_col] = pd.to_datetime(train_df[self._ds_col])

        logger.info(
            "[ProphetForecaster] fit() — rows=%d regressors=%d",
            len(train_df), len(self._extra_regressor_cols),
        )
        self._model.fit(train_df)
        logger.info("[ProphetForecaster] fit complete — elapsed=%.1fs", time.time() - t)

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        self._require_fitted()
        future = self._prepare_future(X)
        forecast = self._model.predict(future)
        return forecast["yhat"].values

    def predict_with_intervals(
        self,
        X: pd.DataFrame,
        confidence: float = 0.95,
    ) -> pd.DataFrame:
        self._require_fitted()
        future = self._prepare_future(X)
        forecast = self._model.predict(future)
        return pd.DataFrame({
            "yhat": forecast["yhat"].values,
            "yhat_lower": forecast["yhat_lower"].values,
            "yhat_upper": forecast["yhat_upper"].values,
        })

    def get_feature_importances(self) -> dict[str, float]:
        # Prophet doesn't expose native importances — use ForecastExplainer instead.
        return {}

    def is_fitted(self) -> bool:
        return self._model is not None

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _prepare_future(self, X: pd.DataFrame) -> pd.DataFrame:
        cols = [self._ds_col] + [c for c in self._extra_regressor_cols if c in X.columns]
        future = X[cols].copy()
        future[self._ds_col] = pd.to_datetime(future[self._ds_col])
        return future
