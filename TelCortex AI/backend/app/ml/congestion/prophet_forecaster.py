"""
congestion/prophet_forecaster — Per-tower Facebook Prophet forecaster.

One Prophet model per tower. Fitted on that tower's historical utilization
series. Produces hourly point-forecasts with uncertainty intervals.

Prophet is optional — if not installed the class degrades gracefully by
raising ImportError with installation instructions (same pattern as LightGBM
in the churn ML stack).

Regressors added to Prophet:
  - latency_ms       (external regressor)
  - active_users     (external regressor)
  - is_peak_hour     (known-in-advance binary regressor)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ProphetForecastResult:
    tower_id: str
    model_version: str
    forecast_horizon_minutes: int
    # List of {ds, yhat, yhat_lower, yhat_upper, congestion_probability}
    point_forecasts: list[dict] = field(default_factory=list)
    # Peak predicted utilization in the horizon window
    peak_utilization: float = 0.0
    # Max congestion probability in the window
    peak_congestion_probability: float = 0.0
    # Average confidence derived from prediction interval width
    confidence_score: float = 0.0
    training_samples: int = 0
    mae: float = 0.0
    rmse: float = 0.0
    notes: str = ""


class ProphetCongestionForecaster:
    """
    Per-tower Prophet-based utilization forecaster.

    Usage:
        forecaster = ProphetCongestionForecaster(tower_id="TWR-001")
        result = forecaster.fit_and_forecast(series, horizon_hours=4)
    """

    algorithm = "prophet"

    def __init__(self, tower_id: str):
        self.tower_id = tower_id
        self._model: Any = None
        self._is_fitted = False
        self._training_samples = 0

    # ------------------------------------------------------------------ #
    # Public interface                                                     #
    # ------------------------------------------------------------------ #

    def fit_and_forecast(
        self,
        series: list[dict],
        horizon_hours: int = 4,
        version: str = "v1",
    ) -> ProphetForecastResult:
        """
        Fit Prophet on `series` and return a horizon forecast.

        `series` format — list of dicts from features.get_utilization_series():
            [{ts: datetime, util: float, active_users: float,
              throughput: float, latency: float, packet_loss: float}]
        """
        try:
            from prophet import Prophet  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "prophet is required for congestion forecasting. "
                "Install it with: pip install prophet"
            ) from exc

        import pandas as pd
        from app.ml.congestion.features import (
            congestion_probability_from_utilization,
            _is_peak_hour,
        )

        if len(series) < 10:
            logger.warning(
                "[Prophet] tower=%s: insufficient history (%d rows) — skipping fit",
                self.tower_id, len(series),
            )
            return self._empty_result(version, horizon_hours * 60)

        logger.info(
            "[Prophet] tower=%s fitting — rows=%d horizon=%dh",
            self.tower_id, len(series), horizon_hours,
        )

        df = pd.DataFrame([
            {
                "ds": s["ts"],
                "y": s["util"],
                "latency_ms": s["latency"],
                "active_users": s["active_users"],
                "is_peak_hour": _is_peak_hour(s["ts"]),
            }
            for s in series
            if s["ts"] is not None
        ]).sort_values("ds").reset_index(drop=True)

        if len(df) < 10:
            return self._empty_result(version, horizon_hours * 60)

        # 80/20 temporal split for evaluation
        split_idx = int(len(df) * 0.8)
        df_train = df.iloc[:split_idx].copy()
        df_test = df.iloc[split_idx:].copy()

        self._model = Prophet(
            daily_seasonality=True,
            weekly_seasonality=True,
            yearly_seasonality=False,
            changepoint_prior_scale=0.05,
            seasonality_prior_scale=10.0,
            uncertainty_samples=300,
            interval_width=0.90,
        )
        self._model.add_regressor("latency_ms", standardize=True)
        self._model.add_regressor("active_users", standardize=True)
        self._model.add_regressor("is_peak_hour", standardize=False)

        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self._model.fit(df_train[["ds", "y", "latency_ms", "active_users", "is_peak_hour"]])

        self._is_fitted = True
        self._training_samples = len(df_train)

        # ── Evaluate on held-out test split ───────────────────────────── #
        mae, rmse = 0.0, 0.0
        if len(df_test) > 0:
            test_pred = self._model.predict(
                df_test[["ds", "latency_ms", "active_users", "is_peak_hour"]]
            )
            residuals = df_test["y"].values - test_pred["yhat"].values
            mae = float(np.mean(np.abs(residuals)))
            rmse = float(np.sqrt(np.mean(residuals ** 2)))
            logger.info(
                "[Prophet] tower=%s eval — MAE=%.2f RMSE=%.2f (test_rows=%d)",
                self.tower_id, mae, rmse, len(df_test),
            )

        # ── Build future regressor frame ──────────────────────────────── #
        last_ts = df["ds"].iloc[-1]
        future_rows = []
        for h in range(1, horizon_hours * 6 + 1):  # 10-min intervals
            future_ts = last_ts + timedelta(minutes=h * 10)
            # Use last known values for external regressors (persistence assumption)
            future_rows.append({
                "ds": future_ts,
                "latency_ms": df["latency_ms"].iloc[-1],
                "active_users": df["active_users"].iloc[-1],
                "is_peak_hour": _is_peak_hour(future_ts),
            })

        future_df = pd.DataFrame(future_rows)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            forecast = self._model.predict(future_df)

        # ── Build point_forecasts list ────────────────────────────────── #
        point_forecasts = []
        for _, row in forecast.iterrows():
            yhat = float(np.clip(row["yhat"], 0.0, 100.0))
            yhat_lower = float(np.clip(row["yhat_lower"], 0.0, 100.0))
            yhat_upper = float(np.clip(row["yhat_upper"], 0.0, 100.0))
            cong_prob = congestion_probability_from_utilization(yhat)
            point_forecasts.append({
                "ts": row["ds"].isoformat(),
                "predicted_utilization": round(yhat, 2),
                "yhat_lower": round(yhat_lower, 2),
                "yhat_upper": round(yhat_upper, 2),
                "congestion_probability": cong_prob,
            })

        peak_util = max((p["predicted_utilization"] for p in point_forecasts), default=0.0)
        peak_cong = max((p["congestion_probability"] for p in point_forecasts), default=0.0)

        # Confidence from average interval width (narrower = more confident)
        avg_width = float(np.mean([
            p["yhat_upper"] - p["yhat_lower"] for p in point_forecasts
        ])) if point_forecasts else 30.0
        confidence = round(max(0.40, min(0.95, 1.0 - avg_width / 100.0)), 4)

        logger.info(
            "[Prophet] tower=%s forecast done — horizon=%dh "
            "peak_util=%.1f%% peak_cong=%.2f confidence=%.3f",
            self.tower_id, horizon_hours, peak_util, peak_cong, confidence,
        )

        return ProphetForecastResult(
            tower_id=self.tower_id,
            model_version=version,
            forecast_horizon_minutes=horizon_hours * 60,
            point_forecasts=point_forecasts,
            peak_utilization=peak_util,
            peak_congestion_probability=peak_cong,
            confidence_score=confidence,
            training_samples=self._training_samples,
            mae=mae,
            rmse=rmse,
            notes=(
                f"Prophet daily+weekly seasonality; "
                f"regressors: latency_ms, active_users, is_peak_hour; "
                f"changepoint_prior=0.05; interval_width=0.90"
            ),
        )

    # ------------------------------------------------------------------ #
    # Fast inference — no refit                                           #
    # ------------------------------------------------------------------ #

    def forecast_only(
        self,
        latest_series: list[dict],
        horizon_hours: int = 4,
        version: str = "v1",
    ) -> "ProphetForecastResult":
        """
        Produce a horizon forecast using the **already-fitted** internal model.

        The Prophet model is NOT re-fitted.  Only the future regressor frame is
        rebuilt from the tail of ``latest_series`` so that the forecast reflects
        current network conditions (latest latency, active_users).

        Raises RuntimeError if the model has not been fitted yet.
        Caller should check ``is_fitted()`` before calling this method.

        This is ~100x faster than ``fit_and_forecast()`` because it skips
        the ``Prophet.fit()`` step (5–20 s) and only runs ``predict()`` (~50 ms).
        """
        if not self._is_fitted or self._model is None:
            raise RuntimeError(
                f"ProphetCongestionForecaster tower={self.tower_id} "
                "is not fitted — call fit_and_forecast() first."
            )

        try:
            from prophet import Prophet  # type: ignore  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "prophet is required. Install with: pip install prophet"
            ) from exc

        import pandas as pd
        import warnings
        from app.ml.congestion.features import (
            congestion_probability_from_utilization,
            _is_peak_hour,
        )

        # Use the latest data point for regressor persistence values
        last = latest_series[-1] if latest_series else {}
        last_ts   = last.get("ts") or datetime.utcnow()
        last_lat  = float(last.get("latency")      or 0.0)
        last_usr  = float(last.get("active_users") or 0.0)

        future_rows = []
        for h in range(1, horizon_hours * 6 + 1):   # 10-min intervals
            future_ts = last_ts + timedelta(minutes=h * 10)
            future_rows.append({
                "ds":           future_ts,
                "latency_ms":   last_lat,
                "active_users": last_usr,
                "is_peak_hour": _is_peak_hour(future_ts),
            })

        future_df = pd.DataFrame(future_rows)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            forecast = self._model.predict(future_df)

        point_forecasts = []
        for _, row in forecast.iterrows():
            yhat       = float(np.clip(row["yhat"],       0.0, 100.0))
            yhat_lower = float(np.clip(row["yhat_lower"], 0.0, 100.0))
            yhat_upper = float(np.clip(row["yhat_upper"], 0.0, 100.0))
            point_forecasts.append({
                "ts":                   row["ds"].isoformat(),
                "predicted_utilization": round(yhat, 2),
                "yhat_lower":           round(yhat_lower, 2),
                "yhat_upper":           round(yhat_upper, 2),
                "congestion_probability": congestion_probability_from_utilization(yhat),
            })

        peak_util = max((p["predicted_utilization"] for p in point_forecasts), default=0.0)
        peak_cong = max((p["congestion_probability"] for p in point_forecasts), default=0.0)

        avg_width = float(np.mean([
            p["yhat_upper"] - p["yhat_lower"] for p in point_forecasts
        ])) if point_forecasts else 30.0
        confidence = round(max(0.40, min(0.95, 1.0 - avg_width / 100.0)), 4)

        logger.debug(
            "[Prophet] forecast_only tower=%s horizon=%dh "
            "peak_util=%.1f%% conf=%.3f (no refit)",
            self.tower_id, horizon_hours, peak_util, confidence,
        )
        return ProphetForecastResult(
            tower_id=self.tower_id,
            model_version=version,
            forecast_horizon_minutes=horizon_hours * 60,
            point_forecasts=point_forecasts,
            peak_utilization=peak_util,
            peak_congestion_probability=peak_cong,
            confidence_score=confidence,
            training_samples=self._training_samples,
            notes="Prophet forecast-only (cached model — no refit)",
        )

    # ------------------------------------------------------------------ #
    # Status helpers                                                       #
    # ------------------------------------------------------------------ #

    def is_fitted(self) -> bool:
        return self._is_fitted

    def _empty_result(self, version: str, horizon_minutes: int) -> ProphetForecastResult:
        return ProphetForecastResult(
            tower_id=self.tower_id,
            model_version=version,
            forecast_horizon_minutes=horizon_minutes,
            notes="Insufficient history for Prophet fit",
        )
