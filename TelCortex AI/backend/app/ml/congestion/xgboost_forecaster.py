"""
congestion/xgboost_forecaster — Global XGBoost regressor for tower congestion.

Trains on data from all towers simultaneously.
At inference time, uses the current 23-feature vector to predict
utilization N steps ahead via recursive multi-step forecasting.

Architecture:
  - Single global model (one model serves all towers)
  - Target: utilization_pct at t + horizon_steps
  - Training: sliding-window over historical network_metrics
  - Evaluation: temporal hold-out (last 20 % of each tower's series)
  - Feature importances stored in model sidecar for explainability
  - SHAP values computed on demand for top-driver attribution
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.ml.congestion.features import FEATURE_NAMES, CONGESTION_THRESHOLD_PCT

logger = logging.getLogger(__name__)


@dataclass
class XGBTrainMetrics:
    mae: float = 0.0
    rmse: float = 0.0
    mape: float = 0.0
    r2: float = 0.0
    congestion_precision: float = 0.0
    congestion_recall: float = 0.0
    congestion_f1: float = 0.0
    congestion_auc: float = 0.0
    training_samples: int = 0
    test_samples: int = 0
    feature_count: int = 23
    feature_importances: dict = field(default_factory=dict)
    notes: str = ""


class XGBoostCongestionModel:
    """
    Global XGBoost regressor — single model across all towers.

    Predicts utilization_pct at t + horizon_steps from the 23-feature vector.
    """

    algorithm = "xgboost"

    def __init__(self):
        self._model: Any = None
        self._feature_names: list[str] = list(FEATURE_NAMES)
        self._horizon_steps: int = 6  # default: 1h ahead at 10-min intervals

    # ------------------------------------------------------------------ #
    # Training                                                             #
    # ------------------------------------------------------------------ #

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        horizon_steps: int = 6,
    ) -> XGBTrainMetrics:
        """
        Train on (X, y) from build_global_feature_matrix().

        Uses temporal 80/20 hold-out (no shuffle) to preserve time ordering.
        Applies tighter regularisation for small datasets (< 1000 rows).
        """
        try:
            from xgboost import XGBRegressor
        except ImportError as exc:
            raise ImportError(
                "xgboost is required. Install with: pip install xgboost>=2.0.0"
            ) from exc

        from sklearn.metrics import (
            mean_absolute_error,
            mean_squared_error,
            r2_score,
            precision_score,
            recall_score,
            f1_score,
            roc_auc_score,
        )

        t0 = time.time()
        self._horizon_steps = horizon_steps
        n = len(X)

        logger.info(
            "[XGBoost-Cong] train() — X.shape=%s horizon_steps=%d",
            X.shape, horizon_steps,
        )

        # ── Temporal split (no shuffle — preserves time order) ────────── #
        split = int(n * 0.8)
        X_train, X_test = X[:split], X[split:]
        y_train, y_test = y[:split], y[split:]
        logger.info(
            "[XGBoost-Cong] train=%d test=%d", len(X_train), len(X_test)
        )

        _small = n < 1000
        params: dict = {
            "n_estimators": 100 if _small else 300,
            "max_depth": 3 if _small else 5,
            "learning_rate": 0.05,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "min_child_weight": 5 if _small else 1,
            "reg_lambda": 5.0 if _small else 1.0,
            "reg_alpha": 0.1 if _small else 0.0,
            "objective": "reg:squarederror",
            "eval_metric": "rmse",
            "random_state": 42,
            "n_jobs": -1,
            "verbosity": 0,
        }
        if _small:
            logger.info("[XGBoost-Cong] small-dataset regularisation applied")

        self._model = XGBRegressor(**params)
        t_fit = time.time()
        self._model.fit(X_train, y_train)
        logger.info("[XGBoost-Cong] fit() elapsed=%.1fs", time.time() - t_fit)

        # ── Regression metrics ────────────────────────────────────────── #
        y_pred = self._model.predict(X_test)
        y_pred_clipped = np.clip(y_pred, 0.0, 100.0)

        mae = float(mean_absolute_error(y_test, y_pred_clipped))
        rmse = float(np.sqrt(mean_squared_error(y_test, y_pred_clipped)))
        r2 = float(r2_score(y_test, y_pred_clipped))

        nonzero_mask = y_test > 1.0
        mape = float(
            np.mean(np.abs((y_test[nonzero_mask] - y_pred_clipped[nonzero_mask])
                           / y_test[nonzero_mask])) * 100
        ) if nonzero_mask.sum() > 0 else 0.0

        logger.info(
            "[XGBoost-Cong] regression metrics — MAE=%.2f RMSE=%.2f "
            "MAPE=%.1f%% R²=%.4f",
            mae, rmse, mape, r2,
        )

        # ── Congestion classification metrics (threshold 80 %) ────────── #
        y_test_bin = (y_test >= CONGESTION_THRESHOLD_PCT).astype(int)
        y_pred_bin = (y_pred_clipped >= CONGESTION_THRESHOLD_PCT).astype(int)
        # Probability proxy: sigmoid of (pred - threshold) / 10
        y_pred_prob = 1.0 / (1.0 + np.exp(-(y_pred_clipped - CONGESTION_THRESHOLD_PCT) / 10.0))

        cong_prec = float(precision_score(y_test_bin, y_pred_bin, zero_division=0))
        cong_rec = float(recall_score(y_test_bin, y_pred_bin, zero_division=0))
        cong_f1 = float(f1_score(y_test_bin, y_pred_bin, zero_division=0))
        try:
            cong_auc = float(roc_auc_score(y_test_bin, y_pred_prob))
        except Exception:
            cong_auc = 0.0

        logger.info(
            "[XGBoost-Cong] congestion class metrics — "
            "precision=%.3f recall=%.3f f1=%.3f auc=%.3f",
            cong_prec, cong_rec, cong_f1, cong_auc,
        )

        # ── Feature importances ───────────────────────────────────────── #
        raw_imp = self._model.feature_importances_
        total = raw_imp.sum() or 1.0
        feature_importances = {
            name: round(float(raw_imp[i]) / total, 4)
            for i, name in enumerate(self._feature_names)
        }
        ranked = sorted(feature_importances.items(), key=lambda kv: -kv[1])
        logger.info(
            "[XGBoost-Cong] top-5 features: %s",
            ", ".join(f"{n}={v:.4f}" for n, v in ranked[:5]),
        )

        logger.info(
            "[XGBoost-Cong] training complete — total_elapsed=%.1fs",
            time.time() - t0,
        )
        return XGBTrainMetrics(
            mae=mae,
            rmse=rmse,
            mape=mape,
            r2=r2,
            congestion_precision=cong_prec,
            congestion_recall=cong_rec,
            congestion_f1=cong_f1,
            congestion_auc=cong_auc,
            training_samples=len(X_train),
            test_samples=len(X_test),
            feature_count=X.shape[1],
            feature_importances=feature_importances,
            notes=(
                f"XGBoost regressor; global model; "
                f"horizon={horizon_steps} steps ({horizon_steps * 10}min); "
                f"temporal 80/20 split; "
                f"regularisation={'heavy' if _small else 'standard'}"
            ),
        )

    # ------------------------------------------------------------------ #
    # Inference                                                            #
    # ------------------------------------------------------------------ #

    def predict_utilization(self, X: np.ndarray) -> float:
        """Predict utilization (0–100) for a single feature vector."""
        if self._model is None:
            raise RuntimeError("Model not trained.")
        pred = float(self._model.predict(X.reshape(1, -1))[0])
        return round(float(np.clip(pred, 0.0, 100.0)), 4)

    def predict_batch(self, X: np.ndarray) -> np.ndarray:
        """Predict utilization for a batch of feature vectors."""
        if self._model is None:
            raise RuntimeError("Model not trained.")
        return np.clip(self._model.predict(X), 0.0, 100.0)

    def get_feature_importances(self) -> dict[str, float]:
        if self._model is None:
            return {}
        raw = self._model.feature_importances_
        total = raw.sum() or 1.0
        return {n: round(float(raw[i]) / total, 4) for i, n in enumerate(self._feature_names)}

    def explain_prediction(
        self, X: np.ndarray, top_n: int = 10
    ) -> list[dict]:
        """
        Return top-N feature contributions via SHAP TreeExplainer.
        Falls back to feature importances if SHAP is unavailable.
        """
        if self._model is None:
            return []
        try:
            import shap
            explainer = shap.TreeExplainer(self._model)
            shap_values = explainer.shap_values(X.reshape(1, -1))[0]
            pairs = sorted(
                zip(self._feature_names, shap_values, X),
                key=lambda t: abs(t[1]),
                reverse=True,
            )
            return [
                {
                    "feature": name,
                    "value": round(float(val), 4),
                    "shap_impact": round(float(shap_v), 4),
                    "direction": "increases_congestion" if shap_v > 0 else "reduces_congestion",
                }
                for name, shap_v, val in pairs[:top_n]
            ]
        except ImportError:
            logger.debug("[XGBoost-Cong] shap not available — using feature importances")
            importances = self.get_feature_importances()
            feat_val = dict(zip(self._feature_names, X))
            return [
                {
                    "feature": name,
                    "value": round(float(feat_val.get(name, 0)), 4),
                    "shap_impact": imp,
                    "direction": "increases_congestion" if imp > 0 else "reduces_congestion",
                }
                for name, imp in sorted(importances.items(), key=lambda kv: -kv[1])[:top_n]
            ]

    def is_fitted(self) -> bool:
        return self._model is not None
