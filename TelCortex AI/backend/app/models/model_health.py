# -*- coding: utf-8 -*-
"""
model_health
============
Unified SQLAlchemy model for tracking ML model health across all five
TelCortex prediction domains.

One row per (domain, model_version) pair.  The ``is_active`` flag marks
the currently deployed version for that domain.

Compatible with both SQLite (development) and PostgreSQL (production).
When DATABASE_URL points to PostgreSQL the ``DateTime(timezone=True)``
columns are stored as ``TIMESTAMP WITH TIME ZONE``; in SQLite they are
plain timestamps (timezone info is kept in the Python object).

Domains
-------
  churn | fraud | congestion | revenue_leakage | tower_failure

Metrics
-------
  accuracy, precision, recall, f1, roc_auc    standard classification
  training_samples, feature_count              dataset dimensions
  last_trained_at                              when the version was built
  extra                                        JSON for domain-specific extras
                                                (e.g. congestion: rmse, mae)

Usage
-----
  from app.models.model_health import ModelHealth, DOMAINS
  record = ModelHealth(domain="churn", model_version="xgboost_v25", ...)
  db.session.add(record); db.session.commit()
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db

DOMAINS: tuple[str, ...] = (
    "churn",
    "fraud",
    "congestion",
    "revenue_leakage",
    "tower_failure",
)

ALGORITHMS: tuple[str, ...] = (
    "xgboost",
    "lightgbm",
    "random_forest",
    "prophet",
    "ensemble",
    "rule_engine",
)


class ModelHealth(db.Model):
    """Per-version model health record for any TelCortex ML domain."""

    __tablename__ = "model_health"
    __table_args__ = (
        # Only one row per (domain, version) pair
        db.UniqueConstraint(
            "domain", "model_version",
            name="uq_model_health_domain_version",
        ),
        # Fast lookup by domain when fetching the active version
        db.Index("ix_model_health_domain_active", "domain", "is_active"),
    )

    id             = db.Column(db.Integer, primary_key=True)
    domain         = db.Column(db.String(30), nullable=False, index=True)
    model_version  = db.Column(db.String(40), nullable=False)
    algorithm      = db.Column(db.String(30), nullable=False, default="rule_engine")

    # ?? Core classification metrics ?????????????????????????????????????? #
    accuracy  = db.Column(db.Float, nullable=True)
    precision = db.Column(db.Float, nullable=True)
    recall    = db.Column(db.Float, nullable=True)
    f1        = db.Column(db.Float, nullable=True)
    roc_auc   = db.Column(db.Float, nullable=True)

    # ?? Dataset information ?????????????????????????????????????????????? #
    training_samples = db.Column(db.Integer, nullable=True)
    feature_count    = db.Column(db.Integer, nullable=True)

    # ?? Status ?????????????????????????????????????????????????????????? #
    is_active = db.Column(db.Boolean, nullable=False, default=False, index=True)
    notes     = db.Column(db.Text, nullable=True)

    # ?? Timestamps (timezone-aware for PostgreSQL) ??????????????????????? #
    last_trained_at = db.Column(db.DateTime(timezone=True), nullable=True)
    recorded_at     = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ?? Domain-specific extended metrics ???????????????????????????????? #
    # e.g. {"cv_roc_auc_mean": 0.84, "rmse": 3.2, "optimal_threshold": 0.48}
    extra = db.Column(db.JSON, nullable=True)

    # ------------------------------------------------------------------ #
    # Helpers                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _r4(v: float | None) -> float | None:
        return round(v, 4) if v is not None else None

    def health_grade(self) -> str:
        """
        Return a traffic-light grade based on ROC-AUC (or F1 fallback).

        "good"     AUC >= 0.80
        "fair"     AUC >= 0.65
        "poor"     AUC < 0.65
        "no_ml"    no metrics (rule engine domain)
        """
        anchor = self.roc_auc if self.roc_auc is not None else self.f1
        if anchor is None:
            return "no_ml"
        if anchor >= 0.80:
            return "good"
        if anchor >= 0.65:
            return "fair"
        return "poor"

    def to_dict(self) -> dict:
        r = self._r4
        return {
            "id":               self.id,
            "domain":           self.domain,
            "model_version":    self.model_version,
            "algorithm":        self.algorithm,
            # Core metrics
            "accuracy":         r(self.accuracy),
            "precision":        r(self.precision),
            "recall":           r(self.recall),
            "f1":               r(self.f1),
            "roc_auc":          r(self.roc_auc),
            # Dataset
            "training_samples": self.training_samples,
            "feature_count":    self.feature_count,
            # Status
            "is_active":        self.is_active,
            "health_grade":     self.health_grade(),
            "notes":            self.notes,
            # Timestamps
            "last_trained_at":  self.last_trained_at.isoformat() if self.last_trained_at else None,
            "recorded_at":      self.recorded_at.isoformat() if self.recorded_at else None,
            # Extras
            "extra":            self.extra or {},
        }
