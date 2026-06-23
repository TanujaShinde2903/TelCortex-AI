# -*- coding: utf-8 -*-
"""
congestion/explainer -- SHAP-based feature attribution for congestion predictions.

Mirrors the design of ChurnExplainer for a regression model instead of a
classifier.  SHAP values represent contributions to the predicted utilization
percentage (e.g. +4.3 means "+4.3% utilization from this feature").

Public API
----------
explain_full(feature_vector, predicted_util, risk_tier, top_n)
    Returns a structured explanation:
    {
        "top_reasons":    [{"feature": str, "impact": int}],  # 0-100 normalised
        "all_drivers":    [{"feature": str, "impact": float, "direction": str}],
        "method":         "shap" | "feature_importance" | "unavailable",
        "confidence":     float,      # fraction of total |SHAP| covered by top_n
        "predicted_util": float,
        "risk_tier":      str,
    }

Falls back to feature-importance proportions (stored in the model after
training) when SHAP is unavailable or fails.  confidence=0.0 and
method="feature_importance" in that case.

Normalisation note
------------------
Raw SHAP values are in utilization-% units and can be negative (features
that pull utilization DOWN).  ``top_reasons`` always contains POSITIVE
contributors only (increases_congestion) normalised to 0-100 percent of
the total absolute SHAP magnitude.  This matches the format used by
ChurnExplainer so every UI consumer can render the same impact-bar widget.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_SHAP_AVAILABLE = False
try:
    import shap as _shap
    _SHAP_AVAILABLE = True
except ImportError:
    logger.warning(
        "shap not installed -- CongestionExplainer SHAP disabled. "
        "pip install shap>=0.45.0"
    )


class CongestionExplainer:
    """
    SHAP feature attribution for XGBoostCongestionModel (regressor).

    Parameters
    ----------
    model : XGBoostCongestionModel
        A fitted congestion model instance.  The underlying XGBRegressor is
        accessed via ``model._model``.
    feature_names : list[str]
        The 23 feature names in the same order as the feature vector.
    """

    def __init__(self, model: Any, feature_names: list[str]):
        self._explainer: Any = None
        self._feature_names  = list(feature_names)
        self._model          = model          # XGBoostCongestionModel wrapper

        if not _SHAP_AVAILABLE:
            return
        if model is None or not getattr(model, "is_fitted", lambda: False)():
            logger.info("[CongExplainer] model not fitted -- SHAP unavailable")
            return
        try:
            raw = getattr(model, "_model", None)  # the underlying XGBRegressor
            if raw is None:
                return
            self._explainer = _shap.TreeExplainer(raw)
            logger.debug(
                "[CongExplainer] TreeExplainer initialised -- %d features",
                len(self._feature_names),
            )
        except Exception:
            logger.exception("[CongExplainer] failed to initialise SHAP TreeExplainer")

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _shap_values(self, feature_vector: np.ndarray) -> np.ndarray | None:
        """Return 1-D SHAP values for the regression target (utilization %)."""
        if self._explainer is None:
            return None
        vec = feature_vector.reshape(1, -1)
        sv = self._explainer.shap_values(vec)
        # Regressor: sv is (1, n_features) -- no class axis
        arr = np.array(sv).flatten()
        return arr

    def _fallback_drivers(
        self,
        feature_vector: np.ndarray,
        top_n: int,
    ) -> list[dict]:
        """
        Fallback attribution using the model's stored feature importances.

        Returns drivers with impact = importance fraction (0-1), scaled to
        the proportion of total importance.  Only non-zero importances are
        returned, ordered descending.
        """
        if self._model is None:
            return []
        try:
            importances: dict[str, float] = self._model.get_feature_importances()
            if not importances:
                return []

            total = sum(importances.values()) or 1.0
            drivers = [
                {
                    "feature":    name,
                    "value":      round(float(feature_vector[i]), 4)
                                  if i < len(feature_vector) else 0.0,
                    "impact":     round(imp / total, 4),
                    "direction":  "increases_congestion",  # importance is always positive
                }
                for i, (name, imp) in enumerate(
                    sorted(importances.items(), key=lambda kv: -kv[1])
                )
                if imp > 0
            ]
            return drivers[:top_n]
        except Exception:
            logger.exception("[CongExplainer] fallback_drivers failed")
            return []

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def explain_full(
        self,
        feature_vector: np.ndarray,
        predicted_util: float,
        risk_tier: str,
        top_n: int = 5,
    ) -> dict:
        """
        Rich structured explanation for a single tower congestion prediction.

        Returns a dict with the following keys:
            top_reasons      list[{feature, impact}]  0-100 normalised, positive only
            all_drivers      list[{feature, impact, direction}]  raw abs(SHAP)
            method           "shap" | "feature_importance" | "unavailable"
            confidence       fraction of total |SHAP| magnitude covered by top_n
            predicted_util   float -- the utilization value being explained
            risk_tier        str

        ``top_reasons`` is in the canonical format consumed by every TelCortex
        UI component (same as ChurnExplainer.explain_full's top_drivers output
        after normalisation in prediction_service).
        """
        base: dict = {
            "top_reasons":    [],
            "all_drivers":    [],
            "method":         "unavailable",
            "confidence":     0.0,
            "predicted_util": round(float(predicted_util), 2),
            "risk_tier":      risk_tier,
        }

        # ?? SHAP path ??????????????????????????????????????????????????? #
        if self._explainer is not None:
            try:
                sv = self._shap_values(feature_vector)
                if sv is not None and len(sv) > 0:
                    all_drivers: list[dict] = []
                    for i, shap_v in enumerate(sv):
                        name = (
                            self._feature_names[i]
                            if i < len(self._feature_names) else f"f{i}"
                        )
                        val = (
                            float(feature_vector[i])
                            if i < len(feature_vector) else 0.0
                        )
                        all_drivers.append({
                            "feature":   name,
                            "value":     round(val, 4),
                            "impact":    round(float(shap_v), 4),
                            "direction": (
                                "increases_congestion" if shap_v > 0
                                else "reduces_congestion"
                            ),
                        })

                    # Sort by |SHAP|
                    all_drivers.sort(key=lambda d: abs(d["impact"]), reverse=True)
                    top_drivers = all_drivers[:top_n]

                    # Confidence: |top_n| / |all|
                    total_mag = float(np.sum(np.abs(sv)))
                    top_mag   = sum(abs(d["impact"]) for d in top_drivers)
                    confidence = round(top_mag / total_mag, 4) if total_mag > 0 else 0.0

                    # Normalise positive drivers to 0-100 relative-impact percentage
                    positive  = [d for d in all_drivers if d["impact"] > 0][:top_n]
                    total_pos = sum(abs(d["impact"]) for d in positive) or 1.0
                    top_reasons = [
                        {
                            "feature": d["feature"],
                            "impact":  int(round(abs(d["impact"]) / total_pos * 100)),
                        }
                        for d in positive
                        if abs(d["impact"]) / total_pos > 0.01   # at least 1%
                    ]

                    base.update({
                        "top_reasons":  top_reasons,
                        "all_drivers":  [
                            {"feature": d["feature"], "impact": d["impact"],
                             "direction": d["direction"]}
                            for d in top_drivers
                        ],
                        "method":       "shap",
                        "confidence":   confidence,
                    })
                    logger.debug(
                        "[CongExplainer] explain_full shap -- util=%.1f%% tier=%s "
                        "conf=%.4f top=%s",
                        predicted_util, risk_tier, confidence,
                        top_reasons[0]["feature"] if top_reasons else "none",
                    )
                    return base

            except Exception:
                logger.exception(
                    "[CongExplainer] SHAP path failed -- falling back to feature_importance"
                )

        # ?? Feature-importance fallback ?????????????????????????????????? #
        fb = self._fallback_drivers(feature_vector, top_n)
        if fb:
            total_fb = sum(d["impact"] for d in fb) or 1.0
            top_reasons = [
                {
                    "feature": d["feature"],
                    "impact":  int(round(d["impact"] / total_fb * 100)),
                }
                for d in fb
                if d["impact"] > 0
            ]
            base.update({
                "top_reasons":  top_reasons,
                "all_drivers":  [
                    {"feature": d["feature"], "impact": d["impact"],
                     "direction": "increases_congestion"}
                    for d in fb
                ],
                "method":       "feature_importance",
                "confidence":   0.0,
            })
            logger.debug(
                "[CongExplainer] explain_full fallback -- util=%.1f%% tier=%s drivers=%d",
                predicted_util, risk_tier, len(fb),
            )
        return base

    # ------------------------------------------------------------------ #
    # Properties                                                           #
    # ------------------------------------------------------------------ #

    @property
    def available(self) -> bool:
        """True when the SHAP TreeExplainer was initialised successfully."""
        return self._explainer is not None
