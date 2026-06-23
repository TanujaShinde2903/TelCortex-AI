"""
forecast_explainer — higher-level driver decomposition for forecasting results.

Combines feature-level SHAP/importance values with temporal context to produce
human-readable driver summaries suitable for dashboard display.

Output format (per driver):
    {
        "feature":    "arpu_trend",
        "importance": 0.312,
        "direction":  "positive",
        "period":     "last_30d",
        "label":      "ARPU Trend",
        "description": "Rising ARPU trend is increasing the forecast positively"
    }
"""
from __future__ import annotations

import logging

import pandas as pd

from app.forecasting.explainability.base_explainer import BaseForecastExplainer
from app.forecasting.explainability.feature_importance_explainer import (
    FeatureImportanceExplainer,
)

logger = logging.getLogger(__name__)

# Human-readable labels and descriptions for known telecom features
_FEATURE_LABELS: dict[str, dict] = {
    "arpu_trend":           {"label": "ARPU Trend",            "period": "last_30d"},
    "data_usage_velocity":  {"label": "Data Usage Velocity",   "period": "last_7d"},
    "drop_rate_ma":         {"label": "Call Drop Rate",        "period": "last_7d"},
    "recharge_gap_trend":   {"label": "Recharge Gap",          "period": "last_30d"},
    "complaint_rate_7d":    {"label": "Complaint Rate",        "period": "last_7d"},
    "active_subs_ratio":    {"label": "Active Subscriber Ratio", "period": "last_30d"},
    "avg_quality_ma_7d":    {"label": "Avg Call Quality",      "period": "last_7d"},
    "intl_ratio_ma":        {"label": "International Call Ratio", "period": "last_7d"},
    "lag_1":                {"label": "Yesterday's Value",     "period": "lag_1d"},
    "lag_7":                {"label": "7-Day Lag",             "period": "lag_7d"},
    "lag_14":               {"label": "14-Day Lag",            "period": "lag_14d"},
    "lag_30":               {"label": "30-Day Lag",            "period": "lag_30d"},
    "rolling_mean_7":       {"label": "7-Day Rolling Mean",    "period": "last_7d"},
    "rolling_mean_30":      {"label": "30-Day Rolling Mean",   "period": "last_30d"},
    "rolling_std_7":        {"label": "7-Day Volatility",      "period": "last_7d"},
    "ewm_span_7":           {"label": "7-Day EWM Trend",       "period": "last_7d"},
    "ewm_span_30":          {"label": "30-Day EWM Trend",      "period": "last_30d"},
    "t":                    {"label": "Time Trend",             "period": "global"},
}

_DIRECTION_TEMPLATES: dict[str, str] = {
    "positive": "{label} is contributing positively to the forecast",
    "negative": "{label} is suppressing the forecast",
    "neutral":  "{label} has a minimal effect on the forecast",
}


class ForecastExplainer:
    """
    Higher-level explainer that enriches raw feature importances with
    human-readable labels, period context, and natural-language descriptions.

    Args:
        base_explainer: Underlying BaseForecastExplainer. Defaults to
                        FeatureImportanceExplainer (SHAP with fallback).
    """

    def __init__(
        self,
        base_explainer: BaseForecastExplainer | None = None,
    ) -> None:
        self._base = base_explainer or FeatureImportanceExplainer()

    def decompose(
        self,
        model,
        X: pd.DataFrame,
        top_n: int = 10,
    ) -> list[dict]:
        """
        Produce an enriched driver decomposition for the given model and features.

        Args:
            model:  A fitted BaseForecastModel.
            X:      Feature DataFrame used for the last inference call.
            top_n:  Number of top drivers to return.

        Returns:
            List of dicts with keys:
            {feature, importance, direction, period, label, description}
        """
        raw_drivers = self._base.explain(model, X, top_n=top_n)
        if not raw_drivers:
            logger.info("[ForecastExplainer] no drivers returned from base explainer")
            return []

        enriched = []
        for driver in raw_drivers:
            feature = driver["feature"]
            direction = driver.get("direction", "neutral")
            meta = _FEATURE_LABELS.get(feature, {
                "label": feature.replace("_", " ").title(),
                "period": "unknown",
            })
            label = meta["label"]
            description = _DIRECTION_TEMPLATES.get(direction, "").format(label=label)
            enriched.append({
                "feature": feature,
                "importance": driver["importance"],
                "direction": direction,
                "period": meta["period"],
                "label": label,
                "description": description,
            })

        logger.debug(
            "[ForecastExplainer] decomposed %d drivers", len(enriched)
        )
        return enriched

    def explain(
        self,
        model,
        X: pd.DataFrame,
        top_n: int = 10,
    ) -> list[dict]:
        """Alias for decompose() to satisfy BaseForecastExplainer interface."""
        return self.decompose(model, X, top_n=top_n)
