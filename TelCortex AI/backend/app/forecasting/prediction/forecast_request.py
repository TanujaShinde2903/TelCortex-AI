"""
forecast_request — ForecastRequest input value object.

Passed to ForecastingService.forecast() to describe what to predict.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ForecastRequest:
    """
    Input descriptor for a forecasting inference request.

    Attributes:
        target_metric:         KPI column to forecast.
                               Supported values: "arpu", "data_usage_mb",
                               "churn_rate", "call_drop_ratio",
                               "active_subscribers", or any numeric column
                               present in the training DataFrame.
        horizon:               Number of days ahead to forecast. Defaults to 30.
        operator_id:           Tenant identifier. Defaults to "default".
        algorithm:             Algorithm to use for inference. If None, the
                               latest saved model for target_metric is used.
        include_explainability: Whether to populate ForecastResult.feature_drivers.
                               Adds overhead; set False for latency-sensitive calls.
        confidence:            Confidence level for prediction intervals (0.0–1.0).
                               Defaults to 0.95 (95% PI).
        start_date:            ISO-format date string for the first forecast day.
                               If None, defaults to tomorrow (UTC).
        extra_context:         Optional dict of additional context passed through
                               to the ForecastResult for downstream consumers.
    """

    target_metric: str
    horizon: int = 30
    operator_id: str = "default"
    algorithm: str | None = None
    include_explainability: bool = False
    confidence: float = 0.95
    start_date: str | None = None
    extra_context: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.horizon < 1:
            raise ValueError(f"horizon must be ≥ 1, got {self.horizon}")
        if not (0.0 < self.confidence < 1.0):
            raise ValueError(
                f"confidence must be between 0 and 1 exclusive, got {self.confidence}"
            )
        if not self.target_metric:
            raise ValueError("target_metric must be a non-empty string")

    def to_dict(self) -> dict:
        return {
            "target_metric": self.target_metric,
            "horizon": self.horizon,
            "operator_id": self.operator_id,
            "algorithm": self.algorithm,
            "include_explainability": self.include_explainability,
            "confidence": self.confidence,
            "start_date": self.start_date,
        }
