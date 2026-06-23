"""
feature_importance_explainer — SHAP-based explainability for tree forecasting models.

Strategy:
    1. Attempt shap.TreeExplainer (requires the model to expose get_booster()).
    2. If SHAP is unavailable or the model has no booster, fall back to
       model.get_feature_importances() (native XGBoost/LightGBM gain scores).
    3. If neither is available (Prophet, LSTM), return an empty list.

This mirrors the approach in app/ml/churn_explainer.py for consistency.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from app.forecasting.explainability.base_explainer import BaseForecastExplainer

logger = logging.getLogger(__name__)


class FeatureImportanceExplainer(BaseForecastExplainer):
    """
    SHAP TreeExplainer with graceful fallback to native feature importances.

    Args:
        use_shap: If True, attempt SHAP before falling back. Defaults to True.
    """

    def __init__(self, use_shap: bool = True) -> None:
        self.use_shap = use_shap
        self._shap_available: bool | None = None

    def explain(
        self,
        model,
        X: pd.DataFrame,
        top_n: int = 10,
    ) -> list[dict]:
        """
        Return the top_n most important features ranked by absolute SHAP value
        (or native importance when SHAP is unavailable).
        """
        if X.empty:
            return []

        # --- Attempt SHAP ---
        if self.use_shap:
            shap_result = self._try_shap(model, X, top_n)
            if shap_result is not None:
                return shap_result

        # --- Fallback: native feature importances ---
        return self._from_native_importances(model, top_n)

    # ------------------------------------------------------------------ #
    # Internal strategies                                                  #
    # ------------------------------------------------------------------ #

    def _try_shap(self, model, X: pd.DataFrame, top_n: int) -> list[dict] | None:
        """Try SHAP TreeExplainer. Returns None if unavailable or fails."""
        if self._shap_available is False:
            return None

        try:
            import shap

            booster = model.get_booster()
            explainer = shap.TreeExplainer(booster)
            shap_values = explainer.shap_values(X.values)

            if isinstance(shap_values, list):
                shap_values = shap_values[0]

            # Mean absolute SHAP across all prediction rows
            mean_abs_shap = np.abs(shap_values).mean(axis=0)
            # Directional sign: positive mean SHAP → positive direction
            mean_signed_shap = shap_values.mean(axis=0)

            self._shap_available = True
            feature_names = list(X.columns)
            indices = np.argsort(mean_abs_shap)[::-1][:top_n]

            return [
                {
                    "feature": feature_names[i],
                    "importance": round(float(mean_abs_shap[i]), 6),
                    "direction": (
                        "positive" if mean_signed_shap[i] > 0.001
                        else "negative" if mean_signed_shap[i] < -0.001
                        else "neutral"
                    ),
                }
                for i in indices
            ]

        except NotImplementedError:
            logger.debug(
                "[FeatureImportanceExplainer] model does not expose a booster "
                "— falling back to native importances"
            )
            self._shap_available = False
            return None
        except ImportError:
            logger.info(
                "[FeatureImportanceExplainer] shap not installed "
                "— falling back to native importances"
            )
            self._shap_available = False
            return None
        except Exception:
            logger.exception(
                "[FeatureImportanceExplainer] SHAP computation failed "
                "— falling back to native importances"
            )
            self._shap_available = False
            return None

    @staticmethod
    def _from_native_importances(model, top_n: int) -> list[dict]:
        """Build explanation list from model.get_feature_importances()."""
        try:
            importances = model.get_feature_importances()
            if not importances:
                return []

            sorted_items = sorted(
                importances.items(), key=lambda kv: abs(kv[1]), reverse=True
            )[:top_n]

            return [
                {
                    "feature": feature,
                    "importance": round(float(score), 6),
                    "direction": "positive" if score >= 0 else "negative",
                }
                for feature, score in sorted_items
            ]
        except Exception:
            logger.exception(
                "[FeatureImportanceExplainer] native importances fallback failed"
            )
            return []
