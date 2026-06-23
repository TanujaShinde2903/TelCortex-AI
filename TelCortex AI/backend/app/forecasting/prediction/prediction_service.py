"""
prediction_service — ForecastingService: primary entry point for the forecasting package.

Responsibilities:
    forecast()  — load latest model → build future feature frame → predict → return result
    retrain()   — delegate to ForecastTrainer → return ForecastResult from TrainResult
    get_available_targets() — return list of target metrics with saved models

Design:
    - Stateless (no module-level model cache) — each call loads from registry.
      Add caching at the route layer if latency becomes a concern.
    - All DB access is confined to this service and the feature transformers.
    - Exceptions are caught and returned as ForecastResult.error, never raised,
      so background-thread callers never crash silently.
    - Must be called within a Flask application context (uses SQLAlchemy).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from app.forecasting.prediction.forecast_request import ForecastRequest
from app.forecasting.prediction.forecast_result import ForecastResult
from app.forecasting.training.trainer_config import TrainerConfig

logger = logging.getLogger(__name__)

_SUPPORTED_TARGETS: list[str] = [
    "arpu",
    "data_usage_mb",
    "churn_rate",
    "call_drop_ratio",
    "active_subscribers",
]


class ForecastingService:
    """
    Stateless forecasting service.

    Usage (within Flask app context):
        svc = ForecastingService()
        result = svc.forecast(ForecastRequest(target_metric="arpu", horizon=30))
    """

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def forecast(self, request: ForecastRequest) -> ForecastResult:
        """
        Generate a point forecast with prediction intervals for request.target_metric.

        Steps:
            1. Load latest saved model from ForecastRegistry
            2. Build a future-date DataFrame (today + horizon days)
            3. Apply the saved FeaturePipeline to produce features
            4. Call model.predict_with_intervals()
            5. Optionally run explainability
            6. Return ForecastResult

        Args:
            request: ForecastRequest describing what to forecast.

        Returns:
            ForecastResult (check .error for failure details).
        """
        logger.info(
            "[ForecastingService] forecast — target=%s horizon=%d operator=%s algorithm=%s",
            request.target_metric, request.horizon,
            request.operator_id, request.algorithm or "latest",
        )

        try:
            from app.forecasting.models.forecast_registry import ForecastRegistry
            registry = ForecastRegistry()

            model, pipeline, version = registry.load_latest_model(
                algorithm=request.algorithm,
                target=request.target_metric,
            )

            if model is None:
                return ForecastResult.error_result(
                    target_metric=request.target_metric,
                    operator_id=request.operator_id,
                    error=(
                        f"No trained model found for target='{request.target_metric}'"
                        f"{' algorithm=' + request.algorithm if request.algorithm else ''}. "
                        "POST /api/forecasting/retrain to train a model first."
                    ),
                )

            # Build future feature frame
            future_df = self._build_future_frame(request, pipeline)
            X_future = pipeline.transform(future_df)

            # Feature column names (exclude date and target columns)
            feature_cols = [
                c for c in X_future.columns
                if c not in ("ds", request.target_metric)
            ]
            X_pred = X_future[feature_cols]

            interval_df = model.predict_with_intervals(
                X_pred, confidence=request.confidence
            )

            predictions = self._build_predictions(request, interval_df)

            # Explainability (optional)
            feature_drivers = None
            if request.include_explainability:
                feature_drivers = self._explain(model, X_pred, version)

            # Retrieve stored validation metrics
            meta = registry.get_model_metadata(version)
            val_metrics = self._extract_metrics(meta, request)

            logger.info(
                "[ForecastingService] forecast complete — version=%s predictions=%d",
                version, len(predictions),
            )

            return ForecastResult(
                target_metric=request.target_metric,
                operator_id=request.operator_id,
                horizon=request.horizon,
                model_version=version or "",
                algorithm=getattr(model, "algorithm", ""),
                predictions=predictions,
                validation_metrics=val_metrics,
                feature_drivers=feature_drivers,
                generated_at=datetime.utcnow(),
            )

        except Exception:
            logger.exception(
                "[ForecastingService] forecast FAILED — target=%s operator=%s",
                request.target_metric, request.operator_id,
            )
            return ForecastResult.error_result(
                target_metric=request.target_metric,
                operator_id=request.operator_id,
                error="Forecast failed — see server logs for details.",
            )

    def retrain(self, config: TrainerConfig) -> ForecastResult:
        """
        Trigger a full training run and return the outcome as a ForecastResult.

        The caller is responsible for providing a training DataFrame.
        This method builds the DataFrame from DB aggregates, trains, and saves.

        Args:
            config: TrainerConfig describing algorithm, target, horizon, etc.

        Returns:
            ForecastResult (check .error for failure details).
        """
        logger.info(
            "[ForecastingService] retrain — target=%s algorithm=%s operator=%s",
            config.target_metric, config.algorithm, config.operator_id,
        )

        try:
            from app.forecasting.training.forecast_trainer import ForecastTrainer

            df = self._build_training_dataframe(config)
            if df is None or len(df) == 0:
                return ForecastResult.error_result(
                    target_metric=config.target_metric,
                    operator_id=config.operator_id,
                    error=(
                        f"No historical data found for target='{config.target_metric}' "
                        f"operator='{config.operator_id}'."
                    ),
                )

            trainer = ForecastTrainer()
            result = trainer.train(df, config)

            if result.error:
                return ForecastResult.error_result(
                    target_metric=config.target_metric,
                    operator_id=config.operator_id,
                    error=result.error,
                )

            logger.info(
                "[ForecastingService] retrain complete — version=%s MAE=%.4f MAPE=%.2f%%",
                result.model_version,
                result.validation_metrics.mae,
                100 * result.validation_metrics.mape,
            )

            return ForecastResult(
                target_metric=config.target_metric,
                operator_id=config.operator_id,
                horizon=config.horizon,
                model_version=result.model_version,
                algorithm=config.algorithm,
                predictions=[],
                validation_metrics=result.validation_metrics,
                generated_at=result.trained_at,
            )

        except Exception:
            logger.exception(
                "[ForecastingService] retrain FAILED — target=%s operator=%s",
                config.target_metric, config.operator_id,
            )
            return ForecastResult.error_result(
                target_metric=config.target_metric,
                operator_id=config.operator_id,
                error="Retrain failed — see server logs for details.",
            )

    def get_available_targets(self, operator_id: str = "default") -> list[str]:
        """
        Return the list of target metrics that have a saved model for this operator.

        Falls back to the full supported targets list if no models are saved yet.
        """
        try:
            from app.forecasting.models.forecast_registry import ForecastRegistry
            registry = ForecastRegistry()
            versions = registry.list_versions()
            if not versions:
                return list(_SUPPORTED_TARGETS)
            targets = set()
            for v in versions:
                for t in _SUPPORTED_TARGETS:
                    if f"_{t}_" in v:
                        targets.add(t)
            return sorted(targets) if targets else list(_SUPPORTED_TARGETS)
        except Exception:
            logger.exception("[ForecastingService] get_available_targets failed")
            return list(_SUPPORTED_TARGETS)

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_future_frame(request: ForecastRequest, pipeline) -> pd.DataFrame:
        """Build a date-only DataFrame for the forecast horizon."""
        if request.start_date:
            start = pd.to_datetime(request.start_date)
        else:
            start = datetime.utcnow().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

        dates = [start + timedelta(days=i) for i in range(request.horizon)]
        df = pd.DataFrame({"ds": dates})
        # Placeholder target column so pipeline transformers don't raise
        df[request.target_metric] = 0.0
        return df

    @staticmethod
    def _build_predictions(
        request: ForecastRequest, interval_df: pd.DataFrame
    ) -> list[dict]:
        """Zip forecast dates with interval predictions."""
        if request.start_date:
            start = pd.to_datetime(request.start_date)
        else:
            start = datetime.utcnow().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

        predictions = []
        for i, row in interval_df.iterrows():
            ds = (start + timedelta(days=i)).date().isoformat()
            predictions.append({
                "ds": ds,
                "yhat": round(float(row["yhat"]), 4),
                "yhat_lower": round(float(row["yhat_lower"]), 4),
                "yhat_upper": round(float(row["yhat_upper"]), 4),
            })
        return predictions

    @staticmethod
    def _explain(model, X: pd.DataFrame, version: str) -> list[dict]:
        """Run explainability and return feature driver list."""
        try:
            from app.forecasting.explainability.feature_importance_explainer import (
                FeatureImportanceExplainer,
            )
            explainer = FeatureImportanceExplainer()
            return explainer.explain(model, X, top_n=10)
        except Exception:
            logger.exception(
                "[ForecastingService] explainability failed for version=%s", version
            )
            return []

    @staticmethod
    def _extract_metrics(meta: dict, request: ForecastRequest):
        """Parse stored validation metrics from registry sidecar."""
        try:
            from app.forecasting.validation.metrics import ForecastMetrics
            m = meta.get("metrics", {})
            if not m:
                return None
            return ForecastMetrics(
                mae=m.get("mae", 0.0),
                rmse=m.get("rmse", 0.0),
                mape=m.get("mape", 0.0),
                smape=m.get("smape", 0.0),
                r2=m.get("r2", 0.0),
                horizon=request.horizon,
                target_metric=request.target_metric,
            )
        except Exception:
            return None

    @staticmethod
    def _build_training_dataframe(config: TrainerConfig) -> Optional[pd.DataFrame]:
        """
        Build a date-indexed historical DataFrame for training.

        Queries daily aggregates from the CDR/subscriber tables for the operator.
        Returns None if no data is found.

        This is a best-effort query — callers can also pass their own DataFrame
        directly to ForecastTrainer.train() for more control.
        """
        try:
            from app.models.cdr import CDRRecord
            from app.extensions import db
            from sqlalchemy import func

            rows = (
                db.session.query(
                    func.date(CDRRecord.created_at).label("ds"),
                    func.avg(CDRRecord.billing_amount).label("arpu"),
                    func.sum(CDRRecord.data_usage_mb).label("data_usage_mb"),
                    func.count(CDRRecord.id).label("active_subscribers"),
                    func.avg(
                        db.case(
                            (CDRRecord.status.in_(["dropped", "failed"]), 1),
                            else_=0,
                        )
                    ).label("call_drop_ratio"),
                )
                .filter(CDRRecord.operator_id == config.operator_id)
                .group_by(func.date(CDRRecord.created_at))
                .order_by(func.date(CDRRecord.created_at))
                .all()
            )

            if not rows:
                return None

            df = pd.DataFrame(rows, columns=["ds", "arpu", "data_usage_mb",
                                              "active_subscribers", "call_drop_ratio"])
            df["ds"] = pd.to_datetime(df["ds"])
            df = df.fillna(0)

            # Add churn_rate as zero placeholder if not the target
            if config.target_metric == "churn_rate" and "churn_rate" not in df.columns:
                df["churn_rate"] = 0.0

            if config.target_metric not in df.columns:
                logger.warning(
                    "[ForecastingService] target '%s' not in aggregated columns — "
                    "available: %s",
                    config.target_metric, list(df.columns),
                )
                return None

            logger.info(
                "[ForecastingService] training dataframe built — rows=%d "
                "target=%s operator=%s",
                len(df), config.target_metric, config.operator_id,
            )
            return df

        except Exception:
            logger.exception(
                "[ForecastingService] failed to build training dataframe — "
                "target=%s operator=%s",
                config.target_metric, config.operator_id,
            )
            return None
