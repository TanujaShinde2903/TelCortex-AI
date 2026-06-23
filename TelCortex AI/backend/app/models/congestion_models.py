"""
congestion_models — SQLAlchemy models for the tower congestion forecasting layer.

Tables:
  tower_congestion_forecasts  — per-tower, per-horizon ML forecast record
  congestion_model_versions   — per-model training-run metadata and evaluation metrics

Both tables are additive and auto-created via db.create_all() on startup.
"""
from __future__ import annotations

from datetime import datetime

from app.extensions import db


class TowerCongestionForecast(db.Model):
    """One row = one forecast for one tower at one point in time."""

    __tablename__ = "tower_congestion_forecasts"

    id = db.Column(db.Integer, primary_key=True)
    tower_id = db.Column(db.String(30), nullable=False, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)

    # When the forecast was generated
    forecasted_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    # Window the forecast is valid for (forecasted_at → forecasted_at + horizon)
    horizon_minutes = db.Column(db.Integer, nullable=False, default=60)
    valid_until = db.Column(db.DateTime, nullable=True, index=True)

    # ── Primary forecast outputs ───────────────────────────────────────── #
    # Model-predicted tower utilization (0–100 %)
    predicted_utilization = db.Column(db.Float, nullable=False, default=0.0)
    # Probability of entering congestion (util > 80 %) in the horizon window
    congestion_probability = db.Column(db.Float, nullable=False, default=0.0)
    # Calibrated model confidence for this specific forecast
    confidence_score = db.Column(db.Float, nullable=False, default=0.0)
    # Risk tier derived from congestion_probability
    congestion_tier = db.Column(db.String(10), nullable=False, default="low")

    # ── Current telemetry snapshot (input to the model) ───────────────── #
    current_utilization = db.Column(db.Float, nullable=True)
    current_active_users = db.Column(db.Integer, nullable=True)
    current_throughput_mbps = db.Column(db.Float, nullable=True)
    current_latency_ms = db.Column(db.Float, nullable=True)
    current_packet_loss_pct = db.Column(db.Float, nullable=True)

    # ── Model attribution ─────────────────────────────────────────────── #
    # "prophet" | "xgboost" | "ensemble"
    model_type = db.Column(db.String(20), nullable=False, default="ensemble")
    model_version = db.Column(db.String(30), nullable=True, index=True)

    # Full 23-feature snapshot used at scoring time (for explainability)
    feature_snapshot = db.Column(db.JSON, nullable=True)

    # Hourly point forecasts for the horizon window:
    # [{ts: ISO, predicted_utilization: float, congestion_probability: float}]
    forecast_series = db.Column(db.JSON, nullable=True)

    # Top contributing features from XGBoost model (SHAP-style)
    # [{feature, value, importance, direction}]
    top_drivers = db.Column(db.JSON, nullable=True)

    def congestion_tier_from_prob(self) -> str:
        p = self.congestion_probability
        if p >= 0.80:
            return "critical"
        if p >= 0.60:
            return "high"
        if p >= 0.40:
            return "medium"
        return "low"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "tower_id": self.tower_id,
            "operator_id": self.operator_id,
            "forecasted_at": self.forecasted_at.isoformat() if self.forecasted_at else None,
            "horizon_minutes": self.horizon_minutes,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "predicted_utilization": round(self.predicted_utilization, 2),
            "congestion_probability": round(self.congestion_probability, 4),
            "confidence_score": round(self.confidence_score, 4),
            "congestion_tier": self.congestion_tier,
            "current_utilization": self.current_utilization,
            "current_active_users": self.current_active_users,
            "current_throughput_mbps": self.current_throughput_mbps,
            "current_latency_ms": self.current_latency_ms,
            "current_packet_loss_pct": self.current_packet_loss_pct,
            "model_type": self.model_type,
            "model_version": self.model_version,
            "forecast_series": self.forecast_series or [],
            "top_drivers": self.top_drivers or [],
        }

    def to_summary_dict(self) -> dict:
        """Lightweight dict for list endpoints (omits series and feature_snapshot)."""
        return {
            "id": self.id,
            "tower_id": self.tower_id,
            "operator_id": self.operator_id,
            "forecasted_at": self.forecasted_at.isoformat() if self.forecasted_at else None,
            "horizon_minutes": self.horizon_minutes,
            "predicted_utilization": round(self.predicted_utilization, 2),
            "congestion_probability": round(self.congestion_probability, 4),
            "confidence_score": round(self.confidence_score, 4),
            "congestion_tier": self.congestion_tier,
            "current_utilization": self.current_utilization,
            "model_type": self.model_type,
            "model_version": self.model_version,
        }


class CongestionModelVersion(db.Model):
    """Per-training-run metadata for congestion forecasting models."""

    __tablename__ = "congestion_model_versions"

    id = db.Column(db.Integer, primary_key=True)
    model_version = db.Column(db.String(30), nullable=False, unique=True, index=True)
    # "prophet" | "xgboost" | "ensemble"
    model_type = db.Column(db.String(20), nullable=False, default="xgboost")
    # "global" or a specific tower_id for per-tower Prophet models
    scope = db.Column(db.String(30), nullable=False, default="global")
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)

    trained_at = db.Column(db.DateTime, default=datetime.utcnow)
    training_samples = db.Column(db.Integer, nullable=True)
    feature_count = db.Column(db.Integer, nullable=True)

    # Regression evaluation metrics (on held-out test split)
    mae = db.Column(db.Float, nullable=True)    # Mean Absolute Error (utilization %)
    rmse = db.Column(db.Float, nullable=True)   # Root Mean Squared Error
    mape = db.Column(db.Float, nullable=True)   # Mean Absolute Percentage Error
    r2 = db.Column(db.Float, nullable=True)     # R² coefficient

    # Congestion-class metrics (threshold = 80% utilization)
    congestion_precision = db.Column(db.Float, nullable=True)
    congestion_recall = db.Column(db.Float, nullable=True)
    congestion_f1 = db.Column(db.Float, nullable=True)
    congestion_auc = db.Column(db.Float, nullable=True)

    forecast_horizon_minutes = db.Column(db.Integer, nullable=True, default=60)
    notes = db.Column(db.Text, nullable=True)
    feature_importances = db.Column(db.JSON, nullable=True)

    def to_dict(self) -> dict:
        def _r(v, n=4):
            return round(v, n) if v is not None else None

        return {
            "id": self.id,
            "model_version": self.model_version,
            "model_type": self.model_type,
            "scope": self.scope,
            "operator_id": self.operator_id,
            "trained_at": self.trained_at.isoformat() if self.trained_at else None,
            "training_samples": self.training_samples,
            "feature_count": self.feature_count,
            "mae": _r(self.mae, 3),
            "rmse": _r(self.rmse, 3),
            "mape": _r(self.mape, 3),
            "r2": _r(self.r2),
            "congestion_precision": _r(self.congestion_precision),
            "congestion_recall": _r(self.congestion_recall),
            "congestion_f1": _r(self.congestion_f1),
            "congestion_auc": _r(self.congestion_auc),
            "forecast_horizon_minutes": self.forecast_horizon_minutes,
            "notes": self.notes,
            "feature_importances": self.feature_importances or {},
        }
