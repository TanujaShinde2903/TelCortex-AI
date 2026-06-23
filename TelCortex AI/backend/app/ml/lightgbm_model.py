"""
LightGBMChurnModel — stub implementation, ready to activate.

To enable: pip install lightgbm  (no code changes needed)
Switch via env var: CHURN_MODEL_ALGORITHM=lightgbm
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.ml.base_model import BaseChurnModel, TrainMetrics

logger = logging.getLogger(__name__)


class LightGBMChurnModel(BaseChurnModel):
    algorithm = "lightgbm"

    def __init__(self):
        self._model = None
        self._feature_names: list[str] = []
        self._check_available()

    @staticmethod
    def _check_available():
        try:
            import lightgbm  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "lightgbm is not installed. Activate with: pip install lightgbm\n"
                "Then set CHURN_MODEL_ALGORITHM=lightgbm in your environment."
            ) from exc

    def train(self, X: np.ndarray, y: np.ndarray, feature_names: list[str] | None = None) -> TrainMetrics:
        import time
        import lightgbm as lgb
        from sklearn.model_selection import train_test_split

        self._feature_names = feature_names or [f"f{i}" for i in range(X.shape[1])]
        pos = int(y.sum())
        neg = len(y) - pos
        scale = neg / pos if pos > 0 else 1.0
        logger.info(
            "[LightGBM] train() called — X.shape=%s y.shape=%s pos=%d neg=%d "
            "churn_rate=%.2f%% scale_pos_weight=%.2f",
            X.shape, y.shape, pos, neg,
            100 * pos / len(y) if len(y) else 0, scale,
        )

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y if pos >= 2 else None
        )
        logger.info(
            "[LightGBM] train/test split — train=%d test=%d (80/20)",
            len(X_train), len(X_test),
        )

        self._model = lgb.LGBMClassifier(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.05,
            scale_pos_weight=scale,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        t_fit = time.time()
        logger.info("[LightGBM] fit() starting")
        self._model.fit(X_train, y_train)
        logger.info("[LightGBM] fit() complete — elapsed=%.1fs", time.time() - t_fit)

        metrics = self.evaluate(X_test, y_test)
        metrics.training_samples = len(X_train)
        metrics.feature_count = X.shape[1]
        metrics.notes = "LightGBM; label: telecom churn simulator"
        logger.info(
            "[LightGBM] evaluation — accuracy=%.3f precision=%.3f recall=%.3f "
            "f1=%.3f roc_auc=%.3f train_samples=%d features=%d",
            metrics.accuracy, metrics.precision, metrics.recall,
            metrics.f1, metrics.roc_auc,
            metrics.training_samples, metrics.feature_count,
        )
        return metrics

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise RuntimeError("Model not trained.")
        probas = self._model.predict_proba(X)
        return probas[:, 1] if probas.ndim > 1 else probas

    def get_feature_importances(self) -> dict[str, float]:
        if self._model is None:
            return {}
        scores = self._model.feature_importances_
        total = scores.sum() or 1.0
        return {name: round(float(scores[i]) / total, 4) for i, name in enumerate(self._feature_names)}

    def get_booster(self) -> Any:
        if self._model is None:
            raise RuntimeError("Model not trained.")
        return self._model.booster_

    def is_fitted(self) -> bool:
        return self._model is not None
