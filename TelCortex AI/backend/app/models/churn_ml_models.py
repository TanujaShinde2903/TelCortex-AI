"""
churn_ml_models — SQLAlchemy models for the ML churn prediction layer.

Tables:
  subscriber_churn_scores  — per-subscriber ML churn probability + SHAP drivers
  model_metrics            — per-training-run evaluation metrics + metadata

Both tables are additive and auto-created via db.create_all() on startup.
Phase 2: churn_forecasts table (cohort-level horizons) deferred until
subscriber-level model AUC ≥ 0.75 in production.
"""
from datetime import datetime
from app.extensions import db


class SubscriberChurnScore(db.Model):
    __tablename__ = "subscriber_churn_scores"

    id = db.Column(db.Integer, primary_key=True)
    subscriber_id = db.Column(db.String(30), nullable=False, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)

    churn_probability = db.Column(db.Float, nullable=False, default=0.0)
    risk_tier = db.Column(db.String(10), nullable=False, default="low")
    retention_action = db.Column(db.String(30), nullable=True)

    # [{feature, value, shap_impact, direction}] — top-3 SHAP drivers
    shap_top_drivers = db.Column(db.JSON, nullable=True)
    # Full 23-feature snapshot at scoring time (for on-demand re-explain)
    feature_snapshot = db.Column(db.JSON, nullable=True)

    model_version = db.Column(db.String(20), nullable=True, index=True)
    scored_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "subscriber_id": self.subscriber_id,
            "operator_id": self.operator_id,
            "churn_probability": round(self.churn_probability, 4),
            "risk_tier": self.risk_tier,
            "retention_action": self.retention_action,
            "shap_top_drivers": self.shap_top_drivers or [],
            "model_version": self.model_version,
            "scored_at": self.scored_at.isoformat() if self.scored_at else None,
        }

    def to_detail_dict(self) -> dict:
        """Extended dict including feature snapshot (for /explain endpoint)."""
        d = self.to_dict()
        d["feature_snapshot"] = self.feature_snapshot or {}
        return d


class ModelMetrics(db.Model):
    __tablename__ = "model_metrics"

    id = db.Column(db.Integer, primary_key=True)
    model_version = db.Column(db.String(20), nullable=False, unique=True, index=True)
    algorithm = db.Column(db.String(30), nullable=False, default="xgboost")

    accuracy = db.Column(db.Float, nullable=True)
    precision = db.Column(db.Float, nullable=True)
    recall = db.Column(db.Float, nullable=True)
    f1 = db.Column(db.Float, nullable=True)
    roc_auc = db.Column(db.Float, nullable=True)

    training_samples = db.Column(db.Integer, nullable=True)
    feature_count = db.Column(db.Integer, nullable=True)
    notes = db.Column(db.Text, nullable=True)

    trained_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Cross-validation scores (StratifiedKFold on training split)
    cv_roc_auc_mean = db.Column(db.Float, nullable=True)
    cv_roc_auc_std = db.Column(db.Float, nullable=True)
    cv_f1_mean = db.Column(db.Float, nullable=True)
    cv_f1_std = db.Column(db.Float, nullable=True)

    # Optimal classification threshold (maximises F1 on the held-out test split)
    optimal_threshold = db.Column(db.Float, nullable=True, default=0.5)

    # Feature name → normalised importance dict
    feature_importances = db.Column(db.JSON, nullable=True)

    # [[TN, FP], [FN, TP]] at optimal_threshold
    confusion_matrix = db.Column(db.JSON, nullable=True)

    # sklearn classification_report(output_dict=True) — per-class + macro/weighted averages
    classification_report = db.Column(db.JSON, nullable=True)

    def to_dict(self) -> dict:
        def _r4(v):
            return round(v, 4) if v is not None else None

        return {
            "id": self.id,
            "model_version": self.model_version,
            "algorithm": self.algorithm,
            # Core test-set metrics
            "accuracy": _r4(self.accuracy),
            "precision": _r4(self.precision),
            "recall": _r4(self.recall),
            "f1": _r4(self.f1),
            "roc_auc": _r4(self.roc_auc),
            "training_samples": self.training_samples,
            "feature_count": self.feature_count,
            "notes": self.notes,
            "trained_at": self.trained_at.isoformat() if self.trained_at else None,
            # Cross-validation metrics
            "cv_roc_auc_mean": _r4(self.cv_roc_auc_mean),
            "cv_roc_auc_std": _r4(self.cv_roc_auc_std),
            "cv_f1_mean": _r4(self.cv_f1_mean),
            "cv_f1_std": _r4(self.cv_f1_std),
            # Threshold, importances, and validation reports
            "optimal_threshold": _r4(self.optimal_threshold),
            "feature_importances": self.feature_importances or {},
            "confusion_matrix": self.confusion_matrix or [],
            "classification_report": self.classification_report or {},
        }
