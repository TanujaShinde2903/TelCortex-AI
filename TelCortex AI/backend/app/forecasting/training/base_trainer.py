"""
base_trainer — abstract interface for all forecasting training orchestrators.

Concrete trainers (ForecastTrainer) inherit from this class.
The interface is intentionally thin: accept a DataFrame and config,
return a TrainResult.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from app.forecasting.training.trainer_config import TrainerConfig
from app.forecasting.validation.metrics import ForecastMetrics

logger = logging.getLogger(__name__)


@dataclass
class TrainResult:
    """
    Outcome of a completed training run.

    Attributes:
        model_version:     Registry version string, e.g. "xgboost_arpu_v3".
        algorithm:         Algorithm used.
        target_metric:     Column that was forecasted.
        operator_id:       Tenant scope.
        training_samples:  Number of rows used for model.fit().
        feature_count:     Number of features in the transformed dataset.
        validation_metrics: Averaged cross-validation metrics.
        trained_at:        UTC timestamp of training completion.
        config:            The TrainerConfig used for this run.
        error:             Non-None if training failed; contains the error message.
        notes:             Free-text notes appended by the trainer.
    """

    model_version: str = ""
    algorithm: str = ""
    target_metric: str = ""
    operator_id: str = "default"
    training_samples: int = 0
    feature_count: int = 0
    validation_metrics: ForecastMetrics = field(default_factory=ForecastMetrics)
    trained_at: datetime = field(default_factory=datetime.utcnow)
    config: TrainerConfig = field(default_factory=TrainerConfig)
    error: str | None = None
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "model_version": self.model_version,
            "algorithm": self.algorithm,
            "target_metric": self.target_metric,
            "operator_id": self.operator_id,
            "training_samples": self.training_samples,
            "feature_count": self.feature_count,
            "validation_metrics": {
                "mae": self.validation_metrics.mae,
                "rmse": self.validation_metrics.rmse,
                "mape": self.validation_metrics.mape,
                "smape": self.validation_metrics.smape,
                "r2": self.validation_metrics.r2,
            },
            "trained_at": self.trained_at.isoformat(),
            "error": self.error,
            "notes": self.notes,
        }


class BaseForecastTrainer(ABC):
    """Abstract base class for forecasting training orchestrators."""

    @abstractmethod
    def train(self, df: pd.DataFrame, config: TrainerConfig) -> TrainResult:
        """
        Execute the full training pipeline on df using the given config.

        Implementations must:
          1. Build and fit a FeaturePipeline
          2. Run cross-validation
          3. Fit the final model on the full training set
          4. Save the model to ForecastRegistry
          5. Return a TrainResult

        Args:
            df:     Time-indexed DataFrame. Must contain config.date_col and
                    config.target_metric columns.
            config: Training configuration.

        Returns:
            TrainResult with version, metrics, and any error details.
        """

    @abstractmethod
    def get_model(self):
        """Return the trained BaseForecastModel instance after train() completes."""

    @abstractmethod
    def get_pipeline(self):
        """Return the fitted FeaturePipeline after train() completes."""
