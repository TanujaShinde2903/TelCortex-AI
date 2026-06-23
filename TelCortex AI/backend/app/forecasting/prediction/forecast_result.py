"""
forecast_result — ForecastResult output value object.

Returned by ForecastingService.forecast() and ForecastingService.retrain().
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.forecasting.validation.metrics import ForecastMetrics


@dataclass
class ForecastResult:
    """
    Output of a forecasting inference or retraining run.

    Attributes:
        target_metric:      KPI that was forecasted.
        operator_id:        Tenant scope.
        horizon:            Days ahead that were forecasted.
        model_version:      Registry version string of the model used.
        algorithm:          Algorithm name.
        predictions:        List of dicts with keys:
                            {ds (ISO date str), yhat, yhat_lower, yhat_upper}.
        validation_metrics: Metrics from the most recent cross-validation run
                            for this model version (None if not available).
        feature_drivers:    List of dicts [{feature, importance, direction}]
                            populated when ForecastRequest.include_explainability=True.
        generated_at:       UTC timestamp of result generation.
        error:              Non-None string if the request failed; all other
                            fields may be empty/None when error is set.
    """

    target_metric: str = ""
    operator_id: str = "default"
    horizon: int = 0
    model_version: str = ""
    algorithm: str = ""
    predictions: list[dict] = field(default_factory=list)
    validation_metrics: Optional[ForecastMetrics] = None
    feature_drivers: Optional[list[dict]] = None
    generated_at: datetime = field(default_factory=datetime.utcnow)
    error: Optional[str] = None

    # ------------------------------------------------------------------ #
    # Serialisation                                                        #
    # ------------------------------------------------------------------ #

    def to_dict(self) -> dict:
        return {
            "target_metric": self.target_metric,
            "operator_id": self.operator_id,
            "horizon": self.horizon,
            "model_version": self.model_version,
            "algorithm": self.algorithm,
            "predictions": self.predictions,
            "validation_metrics": (
                self.validation_metrics.to_dict()
                if self.validation_metrics is not None
                else None
            ),
            "feature_drivers": self.feature_drivers,
            "generated_at": self.generated_at.isoformat(),
            "error": self.error,
        }

    @property
    def ok(self) -> bool:
        """True if the request completed without error."""
        return self.error is None

    @classmethod
    def error_result(
        cls,
        target_metric: str,
        operator_id: str,
        error: str,
    ) -> "ForecastResult":
        """Convenience constructor for error cases."""
        return cls(
            target_metric=target_metric,
            operator_id=operator_id,
            error=error,
        )
