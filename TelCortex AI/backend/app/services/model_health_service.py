# -*- coding: utf-8 -*-
"""
model_health_service
====================
Singleton service for recording and querying ML model health across all five
TelCortex prediction domains.

Public API
----------
    from app.services.model_health_service import get_model_health_service

    svc = get_model_health_service()
    svc.record_metrics("churn", "xgboost_v25", "xgboost", metrics_dict)
    svc.get_domain_health("churn")     -> dict
    svc.get_all_health()               -> dict[domain, dict]
    svc.mark_deployed("churn", "v25")  -> bool
    svc.sync_from_churn_metrics()      -> int  (rows synced)
    svc.auto_populate()                -> dict

Architecture notes
------------------
* Reads churn metrics from the existing ``model_metrics`` table for backward
  compatibility, then mirrors them into the new ``model_health`` table.
* For non-churn domains that only have rule engines, a synthetic "rule_engine"
  record is inserted so the dashboard always shows all 5 domains.
* Thread-safe singleton via double-checked lock.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)
_LOG = "[MODEL_HEALTH]"

_RULE_ENGINE_DOMAINS = ("fraud", "congestion", "revenue_leakage", "tower_failure")


class ModelHealthService:
    """Process-wide singleton for model health tracking."""

    _instance: "ModelHealthService | None" = None
    _singleton_lock = threading.Lock()

    def __new__(cls) -> "ModelHealthService":
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._ready = False
                    cls._instance = inst
        return cls._instance

    def __init__(self) -> None:
        if self._ready:
            return
        self._ready = True
        logger.info("%s ModelHealthService singleton created", _LOG)

    # ------------------------------------------------------------------ #
    # Write operations                                                    #
    # ------------------------------------------------------------------ #

    def record_metrics(
        self,
        domain: str,
        model_version: str,
        algorithm: str,
        metrics: dict,
        trained_at: Optional[datetime] = None,
        training_samples: Optional[int] = None,
        feature_count: Optional[int] = None,
        notes: Optional[str] = None,
        extra: Optional[dict] = None,
        make_active: bool = True,
    ) -> bool:
        """
        Upsert a ModelHealth record for (domain, model_version).

        When ``make_active=True`` (default) the new version becomes the active
        one for that domain and all previous versions are deactivated.

        Returns True on success, False on error.
        """
        try:
            from app.extensions import db
            from app.models.model_health import ModelHealth

            # Deactivate current active versions for this domain if promoting
            if make_active:
                (
                    ModelHealth.query
                    .filter_by(domain=domain, is_active=True)
                    .update({"is_active": False})
                )

            # Upsert (domain, model_version)
            row = ModelHealth.query.filter_by(
                domain=domain, model_version=model_version
            ).first()

            now = datetime.now(timezone.utc)
            if row is None:
                row = ModelHealth(
                    domain=domain,
                    model_version=model_version,
                    algorithm=algorithm,
                )
                db.session.add(row)

            # Always update
            row.algorithm        = algorithm
            row.accuracy         = metrics.get("accuracy")
            row.precision        = metrics.get("precision")
            row.recall           = metrics.get("recall")
            row.f1               = metrics.get("f1")
            row.roc_auc          = metrics.get("roc_auc")
            row.training_samples = training_samples or metrics.get("training_samples")
            row.feature_count    = feature_count or metrics.get("feature_count")
            row.notes            = notes
            row.is_active        = make_active
            row.last_trained_at  = trained_at or metrics.get("trained_at") or now
            row.recorded_at      = now
            row.extra            = extra or {}

            db.session.commit()
            logger.info(
                "%s recorded domain=%s version=%s algo=%s active=%s",
                _LOG, domain, model_version, algorithm, make_active,
            )
            return True

        except Exception:
            logger.exception("%s record_metrics failed domain=%s ver=%s", _LOG, domain, model_version)
            try:
                from app.extensions import db
                db.session.rollback()
            except Exception:
                pass
            return False

    def mark_deployed(self, domain: str, model_version: str) -> bool:
        """Set ``is_active=True`` for (domain, version) and False for all others."""
        try:
            from app.extensions import db
            from app.models.model_health import ModelHealth

            ModelHealth.query.filter_by(domain=domain, is_active=True).update({"is_active": False})
            updated = (
                ModelHealth.query
                .filter_by(domain=domain, model_version=model_version)
                .update({"is_active": True})
            )
            db.session.commit()
            logger.info("%s mark_deployed domain=%s ver=%s rows=%d", _LOG, domain, model_version, updated)
            return updated > 0
        except Exception:
            logger.exception("%s mark_deployed failed", _LOG)
            try:
                from app.extensions import db
                db.session.rollback()
            except Exception:
                pass
            return False

    # ------------------------------------------------------------------ #
    # Read operations                                                     #
    # ------------------------------------------------------------------ #

    def get_domain_health(self, domain: str) -> dict:
        """Return the active ModelHealth record for *domain* as a dict."""
        try:
            from app.models.model_health import ModelHealth

            row = (
                ModelHealth.query
                .filter_by(domain=domain, is_active=True)
                .order_by(ModelHealth.recorded_at.desc())
                .first()
            )
            if row is None:
                # Fall back to most recent record, regardless of active flag
                row = (
                    ModelHealth.query
                    .filter_by(domain=domain)
                    .order_by(ModelHealth.recorded_at.desc())
                    .first()
                )
            if row:
                return row.to_dict()
        except Exception:
            logger.exception("%s get_domain_health failed domain=%s", _LOG, domain)

        return self._not_tracked(domain)

    def get_all_health(self) -> dict[str, dict]:
        """Return {domain: health_dict} for all five domains."""
        from app.models.model_health import DOMAINS

        result: dict[str, dict] = {}
        for domain in DOMAINS:
            result[domain] = self.get_domain_health(domain)
        return result

    def list_versions(self, domain: str) -> list[dict]:
        """Return all ModelHealth rows for *domain*, newest first."""
        try:
            from app.models.model_health import ModelHealth

            rows = (
                ModelHealth.query
                .filter_by(domain=domain)
                .order_by(ModelHealth.recorded_at.desc())
                .all()
            )
            return [r.to_dict() for r in rows]
        except Exception:
            logger.exception("%s list_versions failed domain=%s", _LOG, domain)
            return []

    # ------------------------------------------------------------------ #
    # Bootstrap / sync                                                    #
    # ------------------------------------------------------------------ #

    def sync_from_churn_metrics(self) -> int:
        """
        Mirror rows from the existing ``model_metrics`` (churn) table into
        ``model_health``.  Returns the number of rows synced.
        """
        synced = 0
        try:
            from app.models.churn_ml_models import ModelMetrics

            rows = (
                ModelMetrics.query
                .order_by(ModelMetrics.trained_at.asc())
                .all()
            )
            if not rows:
                return 0

            for i, row in enumerate(rows):
                is_latest = (i == len(rows) - 1)
                trained_at = row.trained_at
                if trained_at and trained_at.tzinfo is None:
                    trained_at = trained_at.replace(tzinfo=timezone.utc)

                ok = self.record_metrics(
                    domain="churn",
                    model_version=row.model_version,
                    algorithm=row.algorithm or "xgboost",
                    metrics={
                        "accuracy":  row.accuracy,
                        "precision": row.precision,
                        "recall":    row.recall,
                        "f1":        row.f1,
                        "roc_auc":   row.roc_auc,
                    },
                    trained_at=trained_at,
                    training_samples=row.training_samples,
                    feature_count=row.feature_count,
                    notes=row.notes,
                    extra={
                        "cv_roc_auc_mean":   row.cv_roc_auc_mean,
                        "cv_roc_auc_std":    row.cv_roc_auc_std,
                        "cv_f1_mean":        row.cv_f1_mean,
                        "cv_f1_std":         row.cv_f1_std,
                        "optimal_threshold": row.optimal_threshold,
                    },
                    make_active=is_latest,
                )
                if ok:
                    synced += 1

            logger.info("%s sync_from_churn_metrics synced=%d rows", _LOG, synced)
        except Exception:
            logger.exception("%s sync_from_churn_metrics failed", _LOG)
        return synced

    def _ensure_rule_engine_stubs(self) -> None:
        """
        Create stub records for domains that only have rule engines so the
        dashboard always shows all 5 rows.
        """
        for domain in _RULE_ENGINE_DOMAINS:
            try:
                from app.models.model_health import ModelHealth

                existing = ModelHealth.query.filter_by(domain=domain).count()
                if existing == 0:
                    self.record_metrics(
                        domain=domain,
                        model_version="rule_engine_v1",
                        algorithm="rule_engine",
                        metrics={},
                        notes="No ML model trained  rule engine active",
                        make_active=True,
                    )
            except Exception:
                logger.exception("%s stub creation failed domain=%s", _LOG, domain)

    def auto_populate(self) -> dict:
        """
        Called at Flask startup.  Syncs existing churn metrics and ensures
        rule-engine stubs exist for all non-churn domains.

        Returns a summary dict.
        """
        synced = self.sync_from_churn_metrics()
        self._ensure_rule_engine_stubs()
        return {"churn_rows_synced": synced, "stubs_ensured": list(_RULE_ENGINE_DOMAINS)}

    # ------------------------------------------------------------------ #
    # Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _not_tracked(domain: str) -> dict:
        return {
            "id":               None,
            "domain":           domain,
            "model_version":    "rule_engine_v1",
            "algorithm":        "rule_engine",
            "accuracy":         None,
            "precision":        None,
            "recall":           None,
            "f1":               None,
            "roc_auc":          None,
            "training_samples": None,
            "feature_count":    None,
            "is_active":        True,
            "health_grade":     "no_ml",
            "notes":            "Not yet tracked in model_health table",
            "last_trained_at":  None,
            "recorded_at":      None,
            "extra":            {},
        }


# ---------------------------------------------------------------------------
# Module-level accessor
# ---------------------------------------------------------------------------

def get_model_health_service() -> ModelHealthService:
    """Return the process-wide ModelHealthService singleton."""
    return ModelHealthService()
