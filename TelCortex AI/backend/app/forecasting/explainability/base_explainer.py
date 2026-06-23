"""
base_explainer — abstract interface for forecasting explainability components.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class BaseForecastExplainer(ABC):
    """Abstract base class for all forecasting explainability strategies."""

    @abstractmethod
    def explain(
        self,
        model,
        X: pd.DataFrame,
        top_n: int = 10,
    ) -> list[dict]:
        """
        Compute feature-level explanations for the given model and feature set.

        Args:
            model:  A fitted BaseForecastModel instance.
            X:      Feature DataFrame (the same X passed to model.predict()).
            top_n:  Maximum number of features to return. Features are ranked
                    by absolute importance, descending.

        Returns:
            List of dicts, each with keys:
                {feature: str, importance: float, direction: "positive"|"negative"|"neutral"}

            Returns an empty list if explanation is unavailable rather than raising.
        """
