"""
BaseChurnModel — abstract base class that every churn algorithm must implement.

All downstream code (scoring service, explainer, registry) depends only on this
interface, keeping concrete algorithm classes interchangeable.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class TrainMetrics:
    # Hold-out test set metrics (computed at optimal_threshold)
    accuracy: float = 0.0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    roc_auc: float = 0.0

    # Dataset dimensions
    training_samples: int = 0
    feature_count: int = 0

    # Human-readable summary (algorithm, flags, CV summary)
    notes: str = ""

    # Extra key-value pairs for algorithm-specific metadata
    extra: dict = field(default_factory=dict)

    # Cross-validation scores (computed on the training split only)
    cv_roc_auc_mean: float = 0.0
    cv_roc_auc_std: float = 0.0
    cv_f1_mean: float = 0.0
    cv_f1_std: float = 0.0

    # Classification threshold that maximises F1 on the test split
    optimal_threshold: float = 0.5

    # Feature name → normalised importance (sums to 1.0)
    feature_importances: dict = field(default_factory=dict)

    # Class distribution of the full input dataset {"pos": n, "neg": n}
    class_distribution: dict = field(default_factory=dict)

    # Confusion matrix [[TN, FP], [FN, TP]] at optimal_threshold
    confusion_matrix: list = field(default_factory=list)

    # Per-class precision/recall/F1 + macro/weighted averages
    # (sklearn classification_report output_dict=True format)
    classification_report_dict: dict = field(default_factory=dict)


class BaseChurnModel(ABC):
    """Abstract interface for all churn prediction models."""

    algorithm: str = "base"

    # ------------------------------------------------------------------ #
    # Abstract interface — every subclass must implement these             #
    # ------------------------------------------------------------------ #

    @abstractmethod
    def train(self, X: np.ndarray, y: np.ndarray) -> TrainMetrics:
        """Train on feature matrix X and binary labels y. Returns evaluation metrics."""

    @abstractmethod
    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return churn probability array of shape (n_samples,) in range [0, 1]."""

    @abstractmethod
    def get_feature_importances(self) -> dict[str, float]:
        """Return dict mapping feature names → importance scores (sum to 1)."""

    @abstractmethod
    def get_booster(self) -> Any:
        """Return the underlying tree booster object required by shap.TreeExplainer."""

    @abstractmethod
    def is_fitted(self) -> bool:
        """Return True if the model has been trained."""

    # ------------------------------------------------------------------ #
    # Concrete helpers shared across all implementations                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def predict_risk_tier(prob: float) -> str:
        """Map a churn probability to a human-readable risk tier."""
        if prob >= 0.75:
            return "critical"
        if prob >= 0.55:
            return "high"
        if prob >= 0.35:
            return "medium"
        return "low"

    @staticmethod
    def recommend_retention_action(prob: float, feature_dict: dict) -> str:
        """Derive a retention action from the probability and top feature values."""
        if prob < 0.35:
            return "monitor"
        dropped = feature_dict.get("dropped_call_ratio", 0)
        signal = feature_dict.get("avg_signal_strength", -70)
        quality = feature_dict.get("avg_quality_score", 3.0)
        complaints = feature_dict.get("complaint_count_30d", 0)
        usage_trend = feature_dict.get("usage_trend_30d", 0)
        if complaints >= 2:
            return "priority_support"
        if dropped > 0.10 or signal < -85:
            return "network_improvement"
        if usage_trend < -0.3:
            return "offer_discount"
        if quality < 2.5:
            return "loyalty_bonus"
        return "plan_upgrade"

    def evaluate(self, X_test: np.ndarray, y_test: np.ndarray) -> TrainMetrics:
        """Compute classification metrics on a held-out test set."""
        from sklearn.metrics import (
            accuracy_score,
            f1_score,
            precision_score,
            recall_score,
            roc_auc_score,
        )

        if not self.is_fitted():
            raise RuntimeError("Model must be trained before evaluation.")

        probas = self.predict_proba(X_test)
        preds = (probas >= 0.5).astype(int)

        try:
            auc = float(roc_auc_score(y_test, probas))
        except Exception:
            auc = 0.0

        return TrainMetrics(
            accuracy=float(accuracy_score(y_test, preds)),
            precision=float(precision_score(y_test, preds, zero_division=0)),
            recall=float(recall_score(y_test, preds, zero_division=0)),
            f1=float(f1_score(y_test, preds, zero_division=0)),
            roc_auc=auc,
            training_samples=len(y_test),
            feature_count=X_test.shape[1] if X_test.ndim > 1 else 1,
        )
