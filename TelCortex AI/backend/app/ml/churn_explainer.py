"""
ChurnExplainer — SHAP-based feature attribution for churn predictions.

Uses shap.TreeExplainer which supports XGBoost, LightGBM, and RandomForest
natively, so no changes are needed when switching algorithms.

Public API
----------
explain(feature_vector, top_n)
    Backward-compatible. Returns list[dict] sorted by abs(shap_impact).
    Each dict: {feature, value, shap_impact, direction}.

explain_full(feature_vector, prediction, risk_tier, top_n)
    Rich structured explanation:
    {
        "prediction":        float,      # churn probability
        "risk_tier":         str,        # "low" | "medium" | "high" | "critical"
        "top_drivers":       list[dict], # top N by abs impact, both directions
        "positive_drivers":  list[dict], # top N that increase churn risk
        "negative_drivers":  list[dict], # top N that decrease churn risk
        "confidence":        float,      # 0–1: fraction of total SHAP covered by top N
        "method":            str         # "shap" | "fallback" | "unavailable"
    }
    Each driver dict: {"feature": str, "impact": float}

    Falls back to domain-heuristic explanations when SHAP is unavailable.
    confidence=0.0 and method="fallback" in that case.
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
        "shap not installed — SHAP explainability disabled. "
        "pip install shap>=0.45.0"
    )


class ChurnExplainer:
    """SHAP-based feature attribution with domain-heuristic fallback."""

    def __init__(self, booster: Any, feature_names: list[str]):
        self._explainer = None
        self._feature_names = list(feature_names)

        if not _SHAP_AVAILABLE:
            return
        try:
            self._explainer = _shap.TreeExplainer(booster)
            logger.debug(
                "[Explainer] TreeExplainer initialised — %d features",
                len(self._feature_names),
            )
        except Exception:
            logger.exception("[Explainer] failed to initialise SHAP TreeExplainer")

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _compute_shap_values(self, feature_vector: np.ndarray) -> np.ndarray | None:
        """
        Return 1-D SHAP values for the positive (churn) class.
        Returns None if computation fails.
        """
        if self._explainer is None:
            return None
        vec = feature_vector.reshape(1, -1)
        sv = self._explainer.shap_values(vec)
        if isinstance(sv, list):
            return np.array(sv[1]).flatten()
        return np.array(sv).flatten()

    def _fallback_drivers(
        self,
        feature_vector: np.ndarray,
        top_n: int,
    ) -> list[dict]:
        """
        Domain-heuristic attribution when SHAP is unavailable.

        Each factor is mapped to a 0–1 risk contribution using the same
        telecom risk thresholds as churn_simulator.py (but independent of
        the trained model weights). Only factors with a non-zero contribution
        are returned.

        Direction is always "increases_churn" for this fallback; negative
        (protective) factors cannot be reliably estimated without model weights.
        Confidence is always 0.0 for fallback explanations.
        """
        def _get(name: str, default: float = 0.0) -> float:
            try:
                idx = self._feature_names.index(name)
                return float(feature_vector[idx])
            except (ValueError, IndexError):
                return default

        factors: list[tuple[str, float, float]] = [
            # (feature_name, raw_value, risk_contribution)
            ("avg_signal_strength",
             _get("avg_signal_strength", -70.0),
             min(1.0, max(0.0, (-75.0 - _get("avg_signal_strength", -70.0)) / 20.0)) * 0.25),
            ("avg_quality_score",
             _get("avg_quality_score", 3.5),
             min(1.0, max(0.0, (3.0 - _get("avg_quality_score", 3.5)) / 2.0)) * 0.25),
            ("dropped_call_ratio",
             _get("dropped_call_ratio", 0.0),
             min(1.0, max(0.0, _get("dropped_call_ratio", 0.0) / 0.08)) * 0.20),
            ("total_calls",
             _get("total_calls", 12.0),
             min(1.0, max(0.0, 1.0 - _get("total_calls", 12.0) / 12.0)) * 0.15),
            ("avg_billing_amount",
             _get("avg_billing_amount", 15.0),
             min(1.0, max(0.0, 1.0 - _get("avg_billing_amount", 15.0) / 15.0)) * 0.15),
            ("recharge_delay_days",
             _get("recharge_delay_days", 0.0),
             min(1.0, max(0.0, _get("recharge_delay_days", 0.0) / 14.0)) * 0.10),
            ("usage_trend_30d",
             _get("usage_trend_30d", 0.0),
             min(1.0, max(0.0, -_get("usage_trend_30d", 0.0))) * 0.10
             if _get("usage_trend_30d", 0.0) < 0 else 0.0),
            ("complaint_count_30d",
             _get("complaint_count_30d", 0.0),
             min(1.0, max(0.0, _get("complaint_count_30d", 0.0) / 3.0)) * 0.10),
        ]

        drivers = [
            {
                "feature": name,
                "value": round(raw, 4),
                "impact": round(contribution, 4),
                "direction": "increases_churn",
            }
            for name, raw, contribution in factors
            if contribution > 0.0
        ]
        drivers.sort(key=lambda d: d["impact"], reverse=True)
        return drivers[:top_n]

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def explain(
        self,
        feature_vector: np.ndarray,
        top_n: int = 3,
    ) -> list[dict]:
        """
        Backward-compatible SHAP explanation.

        Returns a list of dicts sorted by absolute impact (descending):
            [{feature, value, shap_impact, direction}, ...]

        Returns [] gracefully if SHAP is unavailable or computation fails.
        """
        if self._explainer is None:
            return []

        try:
            sv = self._compute_shap_values(feature_vector)
            if sv is None:
                return []

            drivers = [
                {
                    "feature": (
                        self._feature_names[i]
                        if i < len(self._feature_names) else f"f{i}"
                    ),
                    "value": round(
                        float(feature_vector[i])
                        if i < len(feature_vector) else 0.0,
                        4,
                    ),
                    "shap_impact": round(float(impact), 4),
                    "direction": (
                        "increases_churn" if impact > 0 else "decreases_churn"
                    ),
                }
                for i, impact in enumerate(sv)
            ]
            drivers.sort(key=lambda d: abs(d["shap_impact"]), reverse=True)
            return drivers[:top_n]

        except Exception:
            logger.exception("[Explainer] SHAP explain() failed")
            return []

    def explain_full(
        self,
        feature_vector: np.ndarray,
        prediction: float,
        risk_tier: str,
        top_n: int = 3,
    ) -> dict:
        """
        Rich structured explanation for a single subscriber prediction.

        Returns a dict with the following keys:
            prediction        — churn probability (0–1)
            risk_tier         — "low" | "medium" | "high" | "critical"
            top_drivers       — top N by absolute impact (both directions)
            positive_drivers  — top N that increase churn risk
            negative_drivers  — top N that decrease churn risk (protective)
            confidence        — fraction of total SHAP magnitude covered by top_n
            method            — "shap" | "fallback" | "unavailable"

        Each driver in the lists: {"feature": str, "impact": float}

        Falls back to domain-heuristic drivers when SHAP is unavailable.
        confidence=0.0 and method="fallback" in that case.
        """
        base: dict = {
            "prediction": round(float(prediction), 4),
            "risk_tier": risk_tier,
            "top_drivers": [],
            "positive_drivers": [],
            "negative_drivers": [],
            "confidence": 0.0,
            "method": "unavailable",
        }

        # ── SHAP path ─────────────────────────────────────────────────── #
        if self._explainer is not None:
            try:
                sv = self._compute_shap_values(feature_vector)
                if sv is not None:
                    all_drivers: list[dict] = [
                        {
                            "feature": (
                                self._feature_names[i]
                                if i < len(self._feature_names) else f"f{i}"
                            ),
                            "value": round(
                                float(feature_vector[i])
                                if i < len(feature_vector) else 0.0,
                                4,
                            ),
                            "impact": round(float(impact), 4),
                            "direction": (
                                "increases_churn" if impact > 0
                                else "decreases_churn"
                            ),
                        }
                        for i, impact in enumerate(sv)
                    ]

                    all_drivers.sort(
                        key=lambda d: abs(d["impact"]), reverse=True
                    )
                    top_drivers = all_drivers[:top_n]
                    positive = [
                        d for d in all_drivers if d["impact"] > 0
                    ][:top_n]
                    negative = [
                        d for d in all_drivers if d["impact"] < 0
                    ][:top_n]

                    # Confidence: fraction of total SHAP magnitude in top_n
                    total_mag = float(np.sum(np.abs(sv)))
                    top_n_mag = sum(abs(d["impact"]) for d in top_drivers)
                    confidence = (
                        round(top_n_mag / total_mag, 4) if total_mag > 0 else 0.0
                    )

                    base.update(
                        {
                            "top_drivers": [
                                {"feature": d["feature"], "impact": d["impact"]}
                                for d in top_drivers
                            ],
                            "positive_drivers": [
                                {"feature": d["feature"], "impact": d["impact"]}
                                for d in positive
                            ],
                            "negative_drivers": [
                                {"feature": d["feature"], "impact": d["impact"]}
                                for d in negative
                            ],
                            "confidence": confidence,
                            "method": "shap",
                        }
                    )
                    logger.debug(
                        "[Explainer] explain_full — prediction=%.4f tier=%s "
                        "confidence=%.4f top_driver=%s pos=%d neg=%d",
                        prediction, risk_tier, confidence,
                        top_drivers[0]["feature"] if top_drivers else "none",
                        len(positive), len(negative),
                    )
                    return base

            except Exception:
                logger.exception(
                    "[Explainer] explain_full SHAP path failed — falling back to heuristic"
                )

        # ── Fallback (heuristic) path ──────────────────────────────────── #
        fallback = self._fallback_drivers(feature_vector, top_n)
        base.update(
            {
                "top_drivers": [
                    {"feature": d["feature"], "impact": d["impact"]}
                    for d in fallback
                ],
                "positive_drivers": [
                    {"feature": d["feature"], "impact": d["impact"]}
                    for d in fallback
                    if d["impact"] > 0
                ],
                "negative_drivers": [],
                "confidence": 0.0,
                "method": "fallback",
            }
        )
        logger.debug(
            "[Explainer] explain_full using fallback heuristic — "
            "prediction=%.4f tier=%s drivers=%d",
            prediction, risk_tier, len(fallback),
        )
        return base

    # ------------------------------------------------------------------ #
    # Properties                                                           #
    # ------------------------------------------------------------------ #

    @property
    def available(self) -> bool:
        """True if the SHAP TreeExplainer was initialised successfully."""
        return self._explainer is not None
