"""
base_transformer — abstract interface that every feature transformer must implement.

All transformers are stateful (fit stores learned parameters, transform applies them)
so they can be serialised inside a FeaturePipeline via joblib.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import pandas as pd

logger = logging.getLogger(__name__)


class BaseTransformer(ABC):
    """Abstract base class for all forecasting feature transformers."""

    name: str = "base"

    # ------------------------------------------------------------------ #
    # Abstract interface                                                   #
    # ------------------------------------------------------------------ #

    @abstractmethod
    def fit(self, df: pd.DataFrame) -> "BaseTransformer":
        """
        Learn any parameters required for transformation from df.

        Must return self to allow chaining: transformer.fit(df).transform(df).
        Implementations should be idempotent — calling fit() twice replaces
        previously learned state rather than accumulating it.
        """

    @abstractmethod
    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply the transformation to df and return the augmented DataFrame.

        Must not modify df in-place; return a new or copied DataFrame.
        Raises RuntimeError if called before fit().
        """

    @abstractmethod
    def get_feature_names(self) -> list[str]:
        """Return list of column names added by this transformer."""

    # ------------------------------------------------------------------ #
    # Concrete helpers                                                     #
    # ------------------------------------------------------------------ #

    def fit_transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convenience: fit then transform in a single call."""
        return self.fit(df).transform(df)

    def _require_fitted(self) -> None:
        """Raise RuntimeError if the transformer has not been fitted."""
        if not self.is_fitted():
            raise RuntimeError(
                f"{self.__class__.__name__} has not been fitted. Call fit() first."
            )

    @abstractmethod
    def is_fitted(self) -> bool:
        """Return True if fit() has been called successfully."""

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, fitted={self.is_fitted()})"
