"""
forecast_trainer — concrete training orchestrator for the forecasting package.

Pipeline stages:
    1. Validate input DataFrame (date col, target col, min rows)
    2. Build FeaturePipeline (TimeSeriesFeatures + optional TelecomFeatures)
    3. Fit-transform the pipeline on the full dataset
    4. Run TimeSeriesCrossValidator (cv_folds splits)
    5. Fit final model on the complete transformed dataset
    6. Save model + pipeline to ForecastRegistry
    7. Return TrainResult with version, metrics, elapsed time

The trainer stores the trained model and fitted pipeline so prediction_service
can retrieve them without reloading from disk when used in the same process.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime

import numpy as np
import pandas as pd

from app.forecasting.training.base_trainer import BaseForecastTrainer, TrainResult
from app.forecasting.training.trainer_config import TrainerConfig

logger = logging.getLogger(__name__)

_MIN_TRAINING_ROWS = 14


class ForecastTrainer(BaseForecastTrainer):
    """
    Concrete training orchestrator.

    After train() completes successfully:
        trainer.get_model()    → fitted BaseForecastModel
        trainer.get_pipeline() → fitted FeaturePipeline
    """

    def __init__(self) -> None:
        self._model = None
        self._pipeline = None

    # ------------------------------------------------------------------ #
    # BaseForecastTrainer interface                                        #
    # ------------------------------------------------------------------ #

    def train(self, df: pd.DataFrame, config: TrainerConfig) -> TrainResult:
        t_start = time.time()
        logger.info(
            "[ForecastTrainer] training started — algorithm=%s target=%s "
            "operator=%s horizon=%d rows=%d",
            config.algorithm, config.target_metric,
            config.operator_id, config.horizon, len(df),
        )

        # --- Stage 1: Validate ---
        error = self._validate_input(df, config)
        if error:
            logger.error("[ForecastTrainer] validation failed — %s", error)
            return TrainResult(error=error, config=config)

        try:
            # --- Stage 2: Build feature pipeline ---
            pipeline = self._build_pipeline(config)

            # --- Stage 3: Fit-transform ---
            t1 = time.time()
            df_transformed = pipeline.fit_transform(df)
            logger.info(
                "[ForecastTrainer] feature pipeline fitted — features=%d elapsed=%.1fs",
                len(pipeline.get_feature_names()), time.time() - t1,
            )

            # --- Stage 4: Prepare X / y ---
            feature_cols = [
                c for c in df_transformed.columns
                if c not in (config.date_col, config.target_metric)
            ]
            X = df_transformed[feature_cols]
            y = df_transformed[config.target_metric]

            logger.info(
                "[ForecastTrainer] dataset ready — X.shape=%s y.shape=%s",
                X.shape, y.shape,
            )

            # --- Stage 5: Cross-validation ---
            from app.forecasting.validation.cross_validator import TimeSeriesCrossValidator
            from app.forecasting.models.base_forecaster import BaseForecastModel

            model = self._build_model(config)
            validator = TimeSeriesCrossValidator(n_splits=config.cv_folds)
            validation_report = validator.evaluate(model, X, y, config)

            logger.info(
                "[ForecastTrainer] cross-validation complete — "
                "mean_mae=%.4f mean_rmse=%.4f mean_mape=%.4f passed=%s",
                validation_report.mean_mae, validation_report.mean_rmse,
                validation_report.mean_mape, validation_report.passed_threshold,
            )

            if not validation_report.passed_threshold:
                logger.warning(
                    "[ForecastTrainer] MAPE=%.2f%% exceeds threshold=%.2f%% — "
                    "model saved but flagged",
                    100 * validation_report.mean_mape,
                    100 * config.mape_threshold,
                )

            # --- Stage 6: Final fit on full dataset ---
            t2 = time.time()
            model_final = self._build_model(config)
            model_final.fit(X, y)
            logger.info(
                "[ForecastTrainer] final model fitted — elapsed=%.1fs",
                time.time() - t2,
            )

            # --- Stage 7: Save to registry ---
            from app.forecasting.models.forecast_registry import ForecastRegistry
            registry = ForecastRegistry()
            version = registry.next_version(
                algorithm=config.algorithm,
                target=config.target_metric,
            )
            avg_metrics = validation_report.fold_metrics[0] if validation_report.fold_metrics else None
            metrics_dict = {
                "mae": validation_report.mean_mae,
                "rmse": validation_report.mean_rmse,
                "mape": validation_report.mean_mape,
                "smape": avg_metrics.smape if avg_metrics else 0.0,
                "r2": avg_metrics.r2 if avg_metrics else 0.0,
            }
            saved_path = registry.save_model(
                model=model_final,
                pipeline=pipeline,
                version=version,
                config=config,
                metrics_dict=metrics_dict,
            )
            logger.info(
                "[ForecastTrainer] model saved — version=%s path=%s",
                version, saved_path,
            )

            self._model = model_final
            self._pipeline = pipeline

            mean_metrics = validation_report.fold_metrics[0] if validation_report.fold_metrics else None
            from app.forecasting.validation.metrics import ForecastMetrics
            agg_metrics = ForecastMetrics(
                mae=validation_report.mean_mae,
                rmse=validation_report.mean_rmse,
                mape=validation_report.mean_mape,
                smape=mean_metrics.smape if mean_metrics else 0.0,
                r2=mean_metrics.r2 if mean_metrics else 0.0,
                horizon=config.horizon,
                target_metric=config.target_metric,
            )

            logger.info(
                "[ForecastTrainer] training complete — version=%s elapsed=%.1fs",
                version, time.time() - t_start,
            )

            return TrainResult(
                model_version=version,
                algorithm=config.algorithm,
                target_metric=config.target_metric,
                operator_id=config.operator_id,
                training_samples=len(X),
                feature_count=X.shape[1],
                validation_metrics=agg_metrics,
                trained_at=datetime.utcnow(),
                config=config,
                notes=(
                    f"validation_passed={validation_report.passed_threshold}; "
                    f"cv_folds={config.cv_folds}; "
                    f"{'MAPE_THRESHOLD_EXCEEDED' if not validation_report.passed_threshold else 'OK'}"
                ),
            )

        except Exception:
            elapsed = time.time() - t_start
            logger.exception(
                "[ForecastTrainer] UNHANDLED EXCEPTION after %.1fs — "
                "algorithm=%s target=%s operator=%s",
                elapsed, config.algorithm, config.target_metric, config.operator_id,
            )
            return TrainResult(
                error="Training failed — see server logs for full traceback.",
                config=config,
            )

    def get_model(self):
        """Return the trained model (valid after a successful train() call)."""
        return self._model

    def get_pipeline(self):
        """Return the fitted feature pipeline (valid after a successful train() call)."""
        return self._pipeline

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_input(df: pd.DataFrame, config: TrainerConfig) -> str | None:
        if config.date_col not in df.columns:
            return f"date column '{config.date_col}' not found in DataFrame"
        if config.target_metric not in df.columns:
            return f"target column '{config.target_metric}' not found in DataFrame"
        if len(df) < _MIN_TRAINING_ROWS:
            return (
                f"insufficient data: {len(df)} rows "
                f"(need ≥ {_MIN_TRAINING_ROWS})"
            )
        return None

    @staticmethod
    def _build_pipeline(config: TrainerConfig):
        from app.forecasting.feature_engineering.pipeline import FeaturePipeline
        from app.forecasting.feature_engineering.time_series_features import TimeSeriesFeatures
        from app.forecasting.feature_engineering.telecom_features import TelecomFeatures

        transformers = [
            TimeSeriesFeatures(
                target_col=config.target_metric,
                date_col=config.date_col,
                lags=config.lags,
                rolling_windows=config.rolling_windows,
            ),
        ]
        if config.include_telecom_features:
            transformers.append(TelecomFeatures(operator_id=config.operator_id))

        return FeaturePipeline(transformers)

    @staticmethod
    def _build_model(config: TrainerConfig):
        from app.forecasting.models.base_forecaster import ForecastModelFactory
        return ForecastModelFactory.get_model(config.algorithm, config.extra_params)
