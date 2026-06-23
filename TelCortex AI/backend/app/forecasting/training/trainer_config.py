"""
trainer_config — configuration value object for the forecasting training pipeline.

All fields have sensible defaults so callers only need to set what differs
from the standard configuration.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TrainerConfig:
    """
    Full configuration for a single forecasting training run.

    Attributes:
        algorithm:       Model backend. One of: "xgboost", "prophet", "lstm".
        target_metric:   Name of the column in the training DataFrame to forecast.
                         Common values: "arpu", "data_usage_mb", "churn_rate",
                         "call_drop_ratio", "active_subscribers".
        horizon:         Number of days ahead to forecast.
        operator_id:     Tenant scoping for DB queries and model versioning.
        date_col:        Name of the datetime column in the input DataFrame.
        test_size:       Fraction of data to hold out for evaluation (0.0–1.0).
        cv_folds:        Number of TimeSeriesSplit folds for cross-validation.
        mape_threshold:  Maximum acceptable mean MAPE for validation to pass.
                         Training will log a warning if threshold is exceeded.
        random_state:    Seed for reproducibility where applicable.
        lags:            Lag periods passed to TimeSeriesFeatures transformer.
        rolling_windows: Rolling window sizes for TimeSeriesFeatures.
        include_telecom_features: Whether to include TelecomFeatures in the pipeline.
        extra_params:    Algorithm-specific hyperparameter overrides passed
                         directly to the underlying model constructor.
    """

    algorithm: str = "xgboost"
    target_metric: str = "arpu"
    horizon: int = 30
    operator_id: str = "default"
    date_col: str = "ds"
    test_size: float = 0.2
    cv_folds: int = 3
    mape_threshold: float = 0.30
    random_state: int = 42
    lags: list[int] = field(default_factory=lambda: [1, 7, 14, 30])
    rolling_windows: list[int] = field(default_factory=lambda: [7, 14, 30])
    include_telecom_features: bool = True
    extra_params: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Serialise config for logging and registry metadata."""
        return {
            "algorithm": self.algorithm,
            "target_metric": self.target_metric,
            "horizon": self.horizon,
            "operator_id": self.operator_id,
            "date_col": self.date_col,
            "test_size": self.test_size,
            "cv_folds": self.cv_folds,
            "mape_threshold": self.mape_threshold,
            "random_state": self.random_state,
            "lags": self.lags,
            "rolling_windows": self.rolling_windows,
            "include_telecom_features": self.include_telecom_features,
            "extra_params": self.extra_params,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TrainerConfig":
        """Reconstruct a TrainerConfig from a serialised dict."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
