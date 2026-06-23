"""
metrics — ForecastMetrics value object and computation helpers.

Metrics computed:
    MAE   — Mean Absolute Error
    RMSE  — Root Mean Squared Error
    MAPE  — Mean Absolute Percentage Error (excludes zero actuals)
    sMAPE — Symmetric MAPE (handles near-zero actuals more gracefully)
    R²    — Coefficient of determination
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ForecastMetrics:
    """
    Evaluation metrics for a single forecast model or cross-validation fold.

    Attributes:
        mae:           Mean Absolute Error.
        rmse:          Root Mean Squared Error.
        mape:          Mean Absolute Percentage Error (0.0–∞, lower is better).
        smape:         Symmetric MAPE (0.0–2.0).
        r2:            R² score (1.0 = perfect, can be negative).
        horizon:       Forecast horizon (days) this metric was computed on.
        target_metric: Name of the forecasted KPI column.
        fold:          Cross-validation fold index (0 = averaged across folds).
        notes:         Free-text notes from the validator.
    """

    mae: float = 0.0
    rmse: float = 0.0
    mape: float = 0.0
    smape: float = 0.0
    r2: float = 0.0
    horizon: int = 0
    target_metric: str = ""
    fold: int = 0
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "mae": round(self.mae, 6),
            "rmse": round(self.rmse, 6),
            "mape": round(self.mape, 6),
            "smape": round(self.smape, 6),
            "r2": round(self.r2, 6),
            "horizon": self.horizon,
            "target_metric": self.target_metric,
            "fold": self.fold,
            "notes": self.notes,
        }


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    horizon: int = 0,
    target_metric: str = "",
    fold: int = 0,
    notes: str = "",
) -> ForecastMetrics:
    """
    Compute all ForecastMetrics from true and predicted arrays.

    Args:
        y_true:        Ground truth values, shape (n,).
        y_pred:        Predicted values, shape (n,).
        horizon:       Forecast horizon to record in the result.
        target_metric: KPI name to record in the result.
        fold:          CV fold index.
        notes:         Additional context to attach to the result.

    Returns:
        ForecastMetrics with all fields populated.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)

    if len(y_true) == 0:
        logger.warning("[compute_metrics] empty arrays — returning zero metrics")
        return ForecastMetrics(horizon=horizon, target_metric=target_metric, fold=fold)

    mae = float(np.mean(np.abs(y_true - y_pred)))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))

    # MAPE: skip rows where actual is zero to avoid division by zero
    nonzero_mask = y_true != 0
    if nonzero_mask.any():
        mape = float(np.mean(np.abs((y_true[nonzero_mask] - y_pred[nonzero_mask]) / y_true[nonzero_mask])))
    else:
        mape = 0.0

    # sMAPE: symmetric version, safe against zero actuals
    denom = (np.abs(y_true) + np.abs(y_pred)) / 2
    safe_denom = np.where(denom == 0, 1.0, denom)
    smape = float(np.mean(np.abs(y_true - y_pred) / safe_denom))

    # R²
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    return ForecastMetrics(
        mae=mae,
        rmse=rmse,
        mape=mape,
        smape=smape,
        r2=r2,
        horizon=horizon,
        target_metric=target_metric,
        fold=fold,
        notes=notes,
    )


def average_metrics(metrics_list: list[ForecastMetrics]) -> ForecastMetrics:
    """
    Average a list of per-fold ForecastMetrics into a single summary.

    Preserves horizon and target_metric from the first element.
    Sets fold=0 to indicate this is an aggregate.
    """
    if not metrics_list:
        return ForecastMetrics()

    return ForecastMetrics(
        mae=float(np.mean([m.mae for m in metrics_list])),
        rmse=float(np.mean([m.rmse for m in metrics_list])),
        mape=float(np.mean([m.mape for m in metrics_list])),
        smape=float(np.mean([m.smape for m in metrics_list])),
        r2=float(np.mean([m.r2 for m in metrics_list])),
        horizon=metrics_list[0].horizon,
        target_metric=metrics_list[0].target_metric,
        fold=0,
        notes=f"averaged over {len(metrics_list)} folds",
    )
