"""
xgboost_forecaster — XGBoost regression backend for tabular time-series forecasting.

Uses XGBoostRegressor on lag/rolling features produced by FeaturePipeline.
Prediction intervals are approximated via two quantile regression models
(lower_q and upper_q) trained alongside the primary point estimator.

Hyperparameter defaults are tuned for telecom KPI time-series:
    n_estimators=300   enough trees for stable convergence on small datasets
    max_depth=4        shallow trees reduce overfitting on <1000 rows
    learning_rate=0.05 slow learning rate pairs with subsample for regularisation
    subsample=0.8      stochastic gradient boosting for variance reduction
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from app.forecasting.models.base_forecaster import BaseForecastModel

logger = logging.getLogger(__name__)

_DEFAULT_PARAMS = {
    "n_estimators": 300,
    "max_depth": 4,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "n_jobs": -1,
    "verbosity": 0,
}

_LOWER_QUANTILE = 0.025
_UPPER_QUANTILE = 0.975


class XGBoostForecaster(BaseForecastModel):
    """
    XGBoost-based time-series forecaster.

    Args:
        Keyword arguments are merged with _DEFAULT_PARAMS and forwarded
        to XGBRegressor. This allows per-run hyperparameter overrides via
        TrainerConfig.extra_params.
    """

    algorithm = "xgboost"

    def __init__(self, **kwargs) -> None:
        self._params = {**_DEFAULT_PARAMS, **kwargs}
        self._model = None
        self._model_lower = None
        self._model_upper = None
        self._feature_names: list[str] = []
        self._residual_std: float = 0.0

    # ------------------------------------------------------------------ #
    # BaseForecastModel interface                                          #
    # ------------------------------------------------------------------ #

    def fit(self, X: pd.DataFrame, y: pd.Series) -> None:
        import time
        try:
            from xgboost import XGBRegressor
        except ImportError as exc:
            raise ImportError(
                "xgboost is required. Install with: pip install xgboost>=2.0.0"
            ) from exc

        self._feature_names = list(X.columns)
        X_arr = X.values
        y_arr = y.values

        t = time.time()
        logger.info(
            "[XGBoostForecaster] fit() — X.shape=%s y.shape=%s",
            X_arr.shape, y_arr.shape,
        )

        # Point estimator
        self._model = XGBRegressor(**self._params)
        self._model.fit(X_arr, y_arr)

        # Residual std for interval fallback
        y_pred_train = self._model.predict(X_arr)
        residuals = y_arr - y_pred_train
        self._residual_std = float(np.std(residuals))

        # Quantile regressors for native PI
        try:
            lower_params = {**self._params, "objective": "reg:quantileerror", "quantile_alpha": _LOWER_QUANTILE}
            upper_params = {**self._params, "objective": "reg:quantileerror", "quantile_alpha": _UPPER_QUANTILE}
            self._model_lower = XGBRegressor(**lower_params)
            self._model_lower.fit(X_arr, y_arr)
            self._model_upper = XGBRegressor(**upper_params)
            self._model_upper.fit(X_arr, y_arr)
        except Exception:
            logger.warning(
                "[XGBoostForecaster] quantile regression failed — "
                "will use residual-std intervals as fallback"
            )
            self._model_lower = None
            self._model_upper = None

        logger.info(
            "[XGBoostForecaster] fit complete — elapsed=%.1fs residual_std=%.4f",
            time.time() - t, self._residual_std,
        )

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        self._require_fitted()
        return self._model.predict(X.values)

    def predict_with_intervals(
        self,
        X: pd.DataFrame,
        confidence: float = 0.95,
    ) -> pd.DataFrame:
        self._require_fitted()
        yhat = self._model.predict(X.values)

        if self._model_lower is not None and self._model_upper is not None:
            yhat_lower = self._model_lower.predict(X.values)
            yhat_upper = self._model_upper.predict(X.values)
        else:
            z = 1.96 if confidence >= 0.95 else 1.645
            yhat_lower = yhat - z * self._residual_std
            yhat_upper = yhat + z * self._residual_std

        return pd.DataFrame({
            "yhat": yhat,
            "yhat_lower": yhat_lower,
            "yhat_upper": yhat_upper,
        })

    def get_feature_importances(self) -> dict[str, float]:
        if self._model is None:
            return {}
        scores = self._model.feature_importances_
        total = scores.sum() or 1.0
        return {
            name: round(float(scores[i]) / total, 6)
            for i, name in enumerate(self._feature_names)
        }

    def get_booster(self) -> Any:
        self._require_fitted()
        return self._model.get_booster()

    def is_fitted(self) -> bool:
        return self._model is not None
