"""
validation_report — ValidationReport value object for cross-validation results.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.forecasting.validation.metrics import ForecastMetrics


@dataclass
class ValidationReport:
    """
    Summary of a cross-validation run.

    Attributes:
        fold_metrics:       Per-fold ForecastMetrics list.
        mean_mae:           Average MAE across folds.
        mean_rmse:          Average RMSE across folds.
        mean_mape:          Average MAPE across folds.
        mean_smape:         Average sMAPE across folds.
        mean_r2:            Average R² across folds.
        passed_threshold:   True if mean_mape < configured mape_threshold.
        n_folds:            Number of folds evaluated.
        notes:              Free-text validation summary.
    """

    fold_metrics: list[ForecastMetrics] = field(default_factory=list)
    mean_mae: float = 0.0
    mean_rmse: float = 0.0
    mean_mape: float = 0.0
    mean_smape: float = 0.0
    mean_r2: float = 0.0
    passed_threshold: bool = False
    n_folds: int = 0
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "mean_mae": round(self.mean_mae, 6),
            "mean_rmse": round(self.mean_rmse, 6),
            "mean_mape": round(self.mean_mape, 6),
            "mean_smape": round(self.mean_smape, 6),
            "mean_r2": round(self.mean_r2, 6),
            "passed_threshold": self.passed_threshold,
            "n_folds": self.n_folds,
            "notes": self.notes,
            "fold_metrics": [m.to_dict() for m in self.fold_metrics],
        }

    @classmethod
    def from_fold_metrics(
        cls,
        fold_metrics: list[ForecastMetrics],
        mape_threshold: float = 0.30,
        notes: str = "",
    ) -> "ValidationReport":
        """Construct a ValidationReport by aggregating fold-level metrics."""
        if not fold_metrics:
            return cls(notes="no folds evaluated")

        import numpy as np

        return cls(
            fold_metrics=fold_metrics,
            mean_mae=float(np.mean([m.mae for m in fold_metrics])),
            mean_rmse=float(np.mean([m.rmse for m in fold_metrics])),
            mean_mape=float(np.mean([m.mape for m in fold_metrics])),
            mean_smape=float(np.mean([m.smape for m in fold_metrics])),
            mean_r2=float(np.mean([m.r2 for m in fold_metrics])),
            passed_threshold=float(np.mean([m.mape for m in fold_metrics])) < mape_threshold,
            n_folds=len(fold_metrics),
            notes=notes,
        )
