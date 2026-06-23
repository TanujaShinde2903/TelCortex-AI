"""
pipeline — composable feature engineering pipeline for forecasting.

Chains multiple BaseTransformer instances sequentially.
Each transformer receives the output DataFrame of the previous one,
allowing incremental feature enrichment.

Usage:
    pipeline = FeaturePipeline([
        TimeSeriesFeatures(target_col="arpu", date_col="ds"),
        TelecomFeatures(operator_id="acme"),
    ])
    X_train = pipeline.fit_transform(train_df)
    X_test  = pipeline.transform(test_df)
"""
from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

from app.forecasting.feature_engineering.base_transformer import BaseTransformer

logger = logging.getLogger(__name__)


class FeaturePipeline:
    """
    Sequential pipeline that applies a list of BaseTransformer instances
    in order, passing each transformer's output as the next transformer's input.

    Args:
        transformers: Ordered list of BaseTransformer instances.
    """

    def __init__(self, transformers: Optional[list[BaseTransformer]] = None) -> None:
        self.transformers: list[BaseTransformer] = transformers or []
        self._fitted = False

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def add(self, transformer: BaseTransformer) -> "FeaturePipeline":
        """Append a transformer to the end of the pipeline. Returns self."""
        if self._fitted:
            logger.warning(
                "[FeaturePipeline] adding transformer after fit() — "
                "call fit() again before transform()"
            )
        self.transformers.append(transformer)
        return self

    def fit(self, df: pd.DataFrame) -> "FeaturePipeline":
        """
        Fit every transformer in order, passing the transformed output
        of each step as training data to the next step's fit().
        """
        if not self.transformers:
            logger.warning("[FeaturePipeline] fit() called with no transformers")
            self._fitted = True
            return self

        current_df = df
        for i, transformer in enumerate(self.transformers):
            logger.debug(
                "[FeaturePipeline] fitting step %d/%d: %s",
                i + 1, len(self.transformers), transformer.name,
            )
            transformer.fit(current_df)
            current_df = transformer.transform(current_df)

        self._fitted = True
        logger.info(
            "[FeaturePipeline] fitted — steps=%d total_features=%d",
            len(self.transformers), len(self.get_feature_names()),
        )
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all fitted transformers sequentially."""
        if not self._fitted:
            raise RuntimeError(
                "FeaturePipeline has not been fitted. Call fit() or fit_transform() first."
            )
        current_df = df
        for transformer in self.transformers:
            current_df = transformer.transform(current_df)
        return current_df

    def fit_transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fit the pipeline then transform df in a single call."""
        return self.fit(df).transform(df)

    def get_feature_names(self) -> list[str]:
        """
        Return all feature column names added by the transformers.
        Only valid after fit() has been called.
        """
        if not self._fitted:
            raise RuntimeError("Pipeline must be fitted before calling get_feature_names().")
        names: list[str] = []
        for transformer in self.transformers:
            names.extend(transformer.get_feature_names())
        return names

    def get_step(self, name: str) -> Optional[BaseTransformer]:
        """Return the first transformer whose .name matches, or None."""
        for t in self.transformers:
            if t.name == name:
                return t
        return None

    @property
    def is_fitted(self) -> bool:
        return self._fitted

    def __len__(self) -> int:
        return len(self.transformers)

    def __repr__(self) -> str:
        names = [t.name for t in self.transformers]
        return f"FeaturePipeline(steps={names}, fitted={self._fitted})"
