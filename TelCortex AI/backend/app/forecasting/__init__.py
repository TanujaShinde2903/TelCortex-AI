"""
TelCortex AI — Forecasting Package

Target-agnostic time-series forecasting for KPIs, usage trends,
and cohort-level metrics. Supports XGBoost, Prophet, and LSTM backends.

Public API:
    ForecastingService  — primary entry point for forecast and retrain
    ForecastRequest     — input value object
    ForecastResult      — output value object
    ForecastRegistry    — versioned model persistence
"""
from __future__ import annotations

from app.forecasting.prediction.forecast_request import ForecastRequest
from app.forecasting.prediction.forecast_result import ForecastResult
from app.forecasting.prediction.prediction_service import ForecastingService
from app.forecasting.models.forecast_registry import ForecastRegistry

__all__ = [
    "ForecastingService",
    "ForecastRequest",
    "ForecastResult",
    "ForecastRegistry",
]
