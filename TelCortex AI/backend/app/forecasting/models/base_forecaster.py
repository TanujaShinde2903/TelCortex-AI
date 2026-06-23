"""
base_forecaster — abstract interface that every forecasting model must implement.

Concrete implementations (XGBoostForecaster, ProphetForecaster, LSTMForecaster)
depend only on this interface so they are interchangeable throughout the package.

Also provides ForecastModelFactory — the single call-site for instantiating
algorithm-specific models, mirroring app/ml/model_factory.py.
"""
from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

_ALGORITHM_MAP: dict[str, str] = {
    "xgboost": "app.forecasting.models.xgboost_forecaster.XGBoostForecaster",
    "prophet": "app.forecasting.models.prophet_forecaster.ProphetForecaster",
    "lstm": "app.forecasting.models.lstm_forecaster.LSTMForecaster",
}


class BaseForecastModel(ABC):
    """
    Abstract base class for all TelCortex forecasting models.

    All implementations must be serialisable by joblib so they can be
    persisted via ForecastRegistry.
    """

    algorithm: str = "base"

    # ------------------------------------------------------------------ #
    # Abstract interface                                                   #
    # ------------------------------------------------------------------ #

    @abstractmethod
    def fit(self, X: pd.DataFrame, y: pd.Series) -> None:
        """
        Train the model on feature matrix X and target series y.

        X rows are ordered chronologically; implementations must not shuffle.
        """

    @abstractmethod
    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """
        Return point predictions as a 1-D numpy array of shape (n_samples,).

        Raises RuntimeError if called before fit().
        """

    @abstractmethod
    def predict_with_intervals(
        self,
        X: pd.DataFrame,
        confidence: float = 0.95,
    ) -> pd.DataFrame:
        """
        Return a DataFrame with columns [yhat, yhat_lower, yhat_upper].

        yhat_lower and yhat_upper bound the (confidence * 100)% prediction
        interval. Implementations that don't support native intervals should
        approximate using a ±1.96 × residual std heuristic.

        Raises RuntimeError if called before fit().
        """

    @abstractmethod
    def get_feature_importances(self) -> dict[str, float]:
        """
        Return feature name → normalised importance mapping.

        Returns an empty dict for models without native feature importances
        (e.g. Prophet — use ForecastExplainer instead).
        """

    @abstractmethod
    def is_fitted(self) -> bool:
        """Return True if fit() has been called successfully."""

    # ------------------------------------------------------------------ #
    # Concrete helpers                                                     #
    # ------------------------------------------------------------------ #

    def get_booster(self) -> Any:
        """
        Return the underlying booster object required by shap.TreeExplainer.

        Override in tree-based models. Default raises NotImplementedError
        so explainability code can fall back gracefully.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not expose a booster object. "
            "Use FeatureImportanceExplainer with fallback=True."
        )

    def _require_fitted(self) -> None:
        if not self.is_fitted():
            raise RuntimeError(
                f"{self.__class__.__name__} has not been fitted. Call fit() first."
            )

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(algorithm={self.algorithm!r}, fitted={self.is_fitted()})"


class ForecastModelFactory:
    """
    Single call-site for creating forecasting model instances.

    Usage:
        model = ForecastModelFactory.get_model("xgboost")
        model = ForecastModelFactory.get_model()   # reads FORECAST_MODEL_ALGORITHM env var
    """

    @staticmethod
    def get_model(
        algorithm: str | None = None,
        extra_params: dict | None = None,
    ) -> BaseForecastModel:
        """
        Return a fresh (unfitted) instance of the requested forecast model.

        Args:
            algorithm:    One of 'xgboost', 'prophet', 'lstm'.
                          Falls back to FORECAST_MODEL_ALGORITHM env var, then 'xgboost'.
            extra_params: Dict of hyperparameter overrides passed to the model constructor.
        """
        resolved = (
            algorithm
            or os.environ.get("FORECAST_MODEL_ALGORITHM", "xgboost")
        ).lower().strip()

        path = _ALGORITHM_MAP.get(resolved)
        if path is None:
            raise ValueError(
                f"Unknown forecast algorithm: '{resolved}'. "
                f"Supported: {list(_ALGORITHM_MAP)}"
            )

        import importlib
        module_path, class_name = path.rsplit(".", 1)
        module = importlib.import_module(module_path)
        cls = getattr(module, class_name)
        logger.debug("[ForecastModelFactory] creating %s", path)
        return cls(**(extra_params or {}))

    @staticmethod
    def list_algorithms() -> list[str]:
        return list(_ALGORITHM_MAP)
