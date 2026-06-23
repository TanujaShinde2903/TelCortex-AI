"""
cross_validator — time-series aware cross-validation using sklearn TimeSeriesSplit.

TimeSeriesSplit preserves temporal order: training always uses data prior to
the test window. This prevents data leakage which would occur with random K-fold.

For each fold:
    - Clone a fresh model instance via copy.deepcopy
    - Fit on the training slice
    - Predict on the test slice
    - Compute ForecastMetrics
    - Accumulate into ValidationReport

Minimum fold size is enforced: folds with < min_test_size rows are skipped
and a warning is logged.
"""
from __future__ import annotations

import copy
import logging

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit

from app.forecasting.training.trainer_config import TrainerConfig
from app.forecasting.validation.base_validator import BaseForecastValidator
from app.forecasting.validation.metrics import ForecastMetrics, compute_metrics
from app.forecasting.validation.validation_report import ValidationReport

logger = logging.getLogger(__name__)

_MIN_TEST_SIZE = 5


class TimeSeriesCrossValidator(BaseForecastValidator):
    """
    Walk-forward cross-validator for time-series forecasting models.

    Uses sklearn.model_selection.TimeSeriesSplit which guarantees that
    each test fold only uses future data relative to its training fold.

    Args:
        n_splits: Number of folds. Defaults to 3.
    """

    def __init__(self, n_splits: int = 3) -> None:
        self.n_splits = n_splits

    def evaluate(
        self,
        model,
        X: pd.DataFrame,
        y: pd.Series,
        config: TrainerConfig,
    ) -> ValidationReport:
        """Run time-series cross-validation and return a ValidationReport."""
        tscv = TimeSeriesSplit(n_splits=self.n_splits)
        fold_metrics: list[ForecastMetrics] = []

        logger.info(
            "[TimeSeriesCV] starting %d-fold evaluation — target=%s rows=%d",
            self.n_splits, config.target_metric, len(X),
        )

        X_arr = X.values if isinstance(X, pd.DataFrame) else X
        y_arr = y.values if isinstance(y, pd.Series) else y

        for fold_idx, (train_idx, test_idx) in enumerate(tscv.split(X_arr)):
            if len(test_idx) < _MIN_TEST_SIZE:
                logger.warning(
                    "[TimeSeriesCV] fold %d skipped — test size=%d < min=%d",
                    fold_idx + 1, len(test_idx), _MIN_TEST_SIZE,
                )
                continue

            X_train, X_test = X_arr[train_idx], X_arr[test_idx]
            y_train, y_test = y_arr[train_idx], y_arr[test_idx]

            try:
                fold_model = copy.deepcopy(model)
                fold_model.fit(
                    pd.DataFrame(X_train, columns=X.columns),
                    pd.Series(y_train),
                )
                y_pred = fold_model.predict(
                    pd.DataFrame(X_test, columns=X.columns)
                )

                metrics = compute_metrics(
                    y_true=y_test,
                    y_pred=y_pred,
                    horizon=config.horizon,
                    target_metric=config.target_metric,
                    fold=fold_idx + 1,
                )
                fold_metrics.append(metrics)

                logger.info(
                    "[TimeSeriesCV] fold %d — train=%d test=%d "
                    "MAE=%.4f RMSE=%.4f MAPE=%.2f%%",
                    fold_idx + 1, len(X_train), len(X_test),
                    metrics.mae, metrics.rmse, 100 * metrics.mape,
                )

            except Exception:
                logger.exception(
                    "[TimeSeriesCV] fold %d FAILED — skipping fold",
                    fold_idx + 1,
                )

        if not fold_metrics:
            logger.warning(
                "[TimeSeriesCV] no folds completed successfully — "
                "returning empty ValidationReport"
            )
            return ValidationReport(notes="all folds failed or were skipped")

        report = ValidationReport.from_fold_metrics(
            fold_metrics=fold_metrics,
            mape_threshold=config.mape_threshold,
            notes=f"TimeSeriesSplit n_splits={self.n_splits}; completed={len(fold_metrics)}",
        )

        logger.info(
            "[TimeSeriesCV] complete — folds=%d mean_MAE=%.4f mean_RMSE=%.4f "
            "mean_MAPE=%.2f%% passed=%s",
            len(fold_metrics),
            report.mean_mae, report.mean_rmse,
            100 * report.mean_mape, report.passed_threshold,
        )
        return report
