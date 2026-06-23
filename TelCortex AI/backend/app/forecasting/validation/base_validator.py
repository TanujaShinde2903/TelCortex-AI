"""
base_validator — abstract interface for forecasting validators.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from app.forecasting.training.trainer_config import TrainerConfig
from app.forecasting.validation.validation_report import ValidationReport


class BaseForecastValidator(ABC):
    """Abstract base class for all forecasting validators."""

    @abstractmethod
    def evaluate(
        self,
        model,
        X: pd.DataFrame,
        y: pd.Series,
        config: TrainerConfig,
    ) -> ValidationReport:
        """
        Evaluate model quality on (X, y) using the strategy defined by
        the concrete validator.

        Implementations must NOT modify the model in-place — they should
        clone or re-instantiate as needed per fold.

        Args:
            model:  An unfitted BaseForecastModel instance used as a template.
            X:      Feature DataFrame (rows = time steps).
            y:      Target Series aligned with X.
            config: TrainerConfig providing horizon, cv_folds, mape_threshold.

        Returns:
            ValidationReport with per-fold and aggregated metrics.
        """
