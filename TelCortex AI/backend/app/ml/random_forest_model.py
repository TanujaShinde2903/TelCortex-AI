"""
RandomForestChurnModel — sklearn-based stub, immediately usable.

No additional dependencies required.
Switch via: CHURN_MODEL_ALGORITHM=random_forest
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from app.ml.base_model import BaseChurnModel, TrainMetrics

logger = logging.getLogger(__name__)


class RandomForestChurnModel(BaseChurnModel):
    algorithm = "random_forest"

    def __init__(self):
        self._model: RandomForestClassifier | None = None
        self._feature_names: list[str] = []

    def train(self, X: np.ndarray, y: np.ndarray, feature_names: list[str] | None = None) -> TrainMetrics:
        import time

        self._feature_names = feature_names or [f"f{i}" for i in range(X.shape[1])]
        pos = int(y.sum())
        neg = len(y) - pos
        logger.info(
            "[RandomForest] train() called — X.shape=%s y.shape=%s pos=%d neg=%d "
            "churn_rate=%.2f%%",
            X.shape, y.shape, pos, neg,
            100 * pos / len(y) if len(y) else 0,
        )

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y if pos >= 2 else None
        )
        logger.info(
            "[RandomForest] train/test split — train=%d test=%d (80/20)",
            len(X_train), len(X_test),
        )

        self._model = RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        t_fit = time.time()
        logger.info("[RandomForest] fit() starting")
        self._model.fit(X_train, y_train)
        logger.info("[RandomForest] fit() complete — elapsed=%.1fs", time.time() - t_fit)

        metrics = self.evaluate(X_test, y_test)
        metrics.training_samples = len(X_train)
        metrics.feature_count = X.shape[1]
        metrics.notes = "RandomForest (sklearn); label: telecom churn simulator"
        logger.info(
            "[RandomForest] evaluation — accuracy=%.3f precision=%.3f recall=%.3f "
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
        return self._model

    def is_fitted(self) -> bool:
        return self._model is not None
