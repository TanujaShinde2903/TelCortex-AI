# -*- coding: utf-8 -*-
"""
validation_service
==================
Gate-keeper that validates every prediction envelope before it is shown
to users or persisted to the database.

Design contract
---------------
Every ``predict_*`` result from ``prediction_service`` must pass through here
before reaching a UI component or an API response.  The service runs five
deterministic checks and returns a uniform verdict:

    {
        "validated":    True,   # bool  -- safe to show to the user
        "confidence":   92,     # int   -- adjusted prediction confidence [0-100]
        ...                     # additional diagnostic fields (see below)
    }

Full response shape::

    {
        "validated":     bool,
        "confidence":    int,                 # adjusted [0, 100]
        "domain":        str | None,
        "checks": [
            {
                "name":    str,               # one of the five check names
                "passed":  bool,
                "level":   "ok" | "warn" | "fail",
                "message": str,
                "penalty": int,               # confidence deducted by this check
            },
            ...
        ],
        "warnings":      [str, ...],          # human-readable caution messages
        "errors":        [str, ...],          # human-readable failure messages
        "validated_at":  str,                 # ISO-8601 UTC
    }

The five checks
---------------
1. ``prediction_exists``  -- envelope is non-null and contains all required keys.
2. ``data_freshness``     -- timestamp is within the domain-specific age limit.
3. ``source_validity``    -- source string is a recognised ML or rule engine tag.
4. ``model_availability`` -- prediction status is not ``unavailable`` or ``error``.
5. ``timestamp_validity`` -- timestamp parses as ISO-8601 and is not in the future.

Confidence adjustment
---------------------
Each failed or warned check deducts a fixed number of points from the
prediction's original confidence value.  ``validated = True`` unless a
*hard-fail* check fails (checks 1 or 5 are hard; 2, 3, 4 are soft but can
flip ``validated`` when enough confidence is lost).

Singleton usage
---------------
    from app.services.validation_service import get_validation_service

    svc = get_validation_service()
    result = svc.validate(prediction, domain="churn")
    if result["validated"]:
        show_to_user(prediction)
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)

_LOG = "[VALIDATE]"

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Keys that every prediction envelope must carry.
_REQUIRED_KEYS: frozenset[str] = frozenset({
    "probability",
    "risk_level",
    "source",
    "confidence",
    "timestamp",
    "model_version",
    "status",
})

# Recognised source strings (from prediction_service._Source).
_VALID_SOURCES: frozenset[str] = frozenset({
    "XGBoost",
    "Prophet",
    "Ensemble (XGBoost + Prophet)",
    "Rule Engine",
})

# Sources backed by a trained ML model -- no rule-engine penalty.
_ML_SOURCES: frozenset[str] = frozenset({
    "XGBoost",
    "Prophet",
    "Ensemble (XGBoost + Prophet)",
})

# Maximum age (seconds) a prediction timestamp may be before the
# data-freshness check fails.  Lower limits for real-time domains.
_FRESHNESS_LIMITS: dict[str, int] = {
    "fraud":           60,    # real-time fraud: 1 minute
    "tower_failure":   60,    # real-time NOC: 1 minute
    "congestion":     120,    # network forecast: 2 minutes
    "churn":          300,    # subscriber score: 5 minutes
    "revenue_leakage": 300,   # revenue assurance: 5 minutes
    "_default":       300,
}

# Percentage of the freshness limit at which a *warning* is issued.
_FRESHNESS_WARN_PCT = 0.70   # warn when age > 70 % of max age

# Maximum clock-skew tolerance when checking for future timestamps.
_CLOCK_SKEW_SECONDS = 60

# How far in the past a timestamp may be before it is considered
# pathologically stale (hard-fail regardless of domain).
_MAX_ABSOLUTE_AGE_HOURS = 24

# ---------------------------------------------------------------------------
# Penalty table (confidence points deducted per check outcome)
# ---------------------------------------------------------------------------

class _Penalty:
    # Freshness
    FRESH_WARN         = 5    # timestamp age > 70% of domain limit
    FRESH_FAIL         = 20   # timestamp age > 100% of domain limit
    FRESH_STALE        = 40   # timestamp age > 200% of domain limit

    # Source validity
    RULE_ENGINE        = 5    # valid source, but no trained ML model
    SOURCE_UNKNOWN     = 20   # unrecognised source string
    SOURCE_UNAVAILABLE = 35   # source is explicitly "Unavailable"

    # Model availability
    STATUS_FALLBACK    = 5    # rule-engine fallback, no ML model loaded
    STATUS_UNAVAILABLE = 25   # no model and no meaningful rule possible
    STATUS_ERROR       = 35   # unexpected prediction failure

    # Timestamp (hard-fail: validated=False, not just penalty)
    TIMESTAMP_BAD = 100       # unparseable or future timestamp


# ---------------------------------------------------------------------------
# Internal data types
# ---------------------------------------------------------------------------

@dataclass
class _CheckResult:
    name:    str
    passed:  bool
    level:   str        # "ok" | "warn" | "fail"
    message: str
    penalty: int = 0

    def to_dict(self) -> dict:
        return {
            "name":    self.name,
            "passed":  self.passed,
            "level":   self.level,
            "message": self.message,
            "penalty": self.penalty,
        }


@dataclass
class _ValidationResult:
    validated:    bool
    confidence:   int
    domain:       Optional[str]
    checks:       list = field(default_factory=list)
    warnings:     list = field(default_factory=list)
    errors:       list = field(default_factory=list)
    validated_at: str  = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "validated":    self.validated,
            "confidence":   int(max(0, min(100, self.confidence))),
            "domain":       self.domain,
            "checks":       [c.to_dict() for c in self.checks],
            "warnings":     self.warnings,
            "errors":       self.errors,
            "validated_at": self.validated_at,
        }


# ---------------------------------------------------------------------------
# ValidationService
# ---------------------------------------------------------------------------

class ValidationService:
    """
    Process-wide singleton.  Thread-safe; safe to call from any request context.
    """

    _instance: "ValidationService | None" = None
    _singleton_lock = threading.Lock()

    def __new__(cls) -> "ValidationService":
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
        logger.info("%s ValidationService singleton initialised", _LOG)

    # ------------------------------------------------------------------
    # Primary public API
    # ------------------------------------------------------------------

    def validate(
        self,
        prediction: Any,
        domain: Optional[str] = None,
        max_age_seconds: Optional[int] = None,
    ) -> dict:
        """
        Validate a prediction envelope.

        Parameters
        ----------
        prediction:
            The dict returned by any ``PredictionService.predict_*()`` call.
        domain:
            Override domain detection (used to select freshness limit).
            If omitted, the ``"domain"`` field inside *prediction* is used.
        max_age_seconds:
            Override the freshness limit for this call only.

        Returns
        -------
        dict with at least ``{"validated": bool, "confidence": int}``.
        """
        # Resolve domain (from parameter or envelope)
        eff_domain = domain or (
            prediction.get("domain") if isinstance(prediction, dict) else None
        )

        # Run the five checks in order
        checks:   list[_CheckResult] = []
        warnings: list[str]          = []
        errors:   list[str]          = []
        hard_fail = False

        # ---- Check 1: prediction exists ----
        c1 = self._check_prediction_exists(prediction)
        checks.append(c1)
        if not c1.passed:
            # Hard fail -- no point running further checks
            hard_fail = True
            errors.append(c1.message)
            return _ValidationResult(
                validated=False,
                confidence=0,
                domain=eff_domain,
                checks=checks,
                warnings=warnings,
                errors=errors,
            ).to_dict()

        # ---- Check 5: timestamp validity (run early; needed by freshness) ----
        c5 = self._check_timestamp_validity(prediction)
        checks.append(c5)
        if not c5.passed:
            hard_fail = True
            errors.append(c5.message)

        # ---- Check 2: data freshness ----
        eff_limit = max_age_seconds or _FRESHNESS_LIMITS.get(
            eff_domain or "", _FRESHNESS_LIMITS["_default"]
        )
        c2 = self._check_data_freshness(prediction, eff_limit)
        checks.append(c2)
        if c2.level == "warn":
            warnings.append(c2.message)
        elif not c2.passed:
            errors.append(c2.message)

        # Emit / auto-resolve an Alert record for freshness violations.
        # Fire-and-forget: failures here must not affect the validation result.
        self._emit_staleness_alert(c2, eff_domain, prediction, eff_limit)

        # ---- Check 3: source validity ----
        c3 = self._check_source_validity(prediction)
        checks.append(c3)
        if c3.level == "warn":
            warnings.append(c3.message)
        elif not c3.passed:
            errors.append(c3.message)

        # ---- Check 4: model availability ----
        c4 = self._check_model_availability(prediction)
        checks.append(c4)
        if c4.level == "warn":
            warnings.append(c4.message)
        elif not c4.passed:
            errors.append(c4.message)

        # ---- Compute adjusted confidence ----
        total_penalty = sum(c.penalty for c in checks)
        original_conf = int(prediction.get("confidence", 50) or 50)
        adjusted_conf = max(0, original_conf - total_penalty)

        # Hard-fail conditions beyond checks 1 and 5:
        #   - source "Unavailable" means no prediction engine produced a result
        #   - status "unavailable" or "error" means no usable prediction exists
        source = prediction.get("source", "")
        status = prediction.get("status", "")
        if source == "Unavailable" or status in ("unavailable", "error"):
            hard_fail = True

        # Soft guard: too many simultaneous penalties wipe out all confidence
        validated = (not hard_fail) and (adjusted_conf > 0)

        log_fn = logger.info if validated else logger.warning
        log_fn(
            "%s domain=%s validated=%s conf=%d->%d penalties=%d",
            _LOG, eff_domain or "?", validated,
            original_conf, adjusted_conf, total_penalty,
        )

        return _ValidationResult(
            validated=validated,
            confidence=adjusted_conf,
            domain=eff_domain,
            checks=checks,
            warnings=warnings,
            errors=errors,
        ).to_dict()

    def validate_batch(
        self,
        predictions: list[dict],
        domain: Optional[str] = None,
        max_age_seconds: Optional[int] = None,
    ) -> list[dict]:
        """
        Validate a list of prediction envelopes.

        Returns a parallel list of validation results in the same order.
        Never raises -- individual validation errors are captured per item.
        """
        results: list[dict] = []
        for i, pred in enumerate(predictions):
            try:
                results.append(self.validate(pred, domain=domain,
                                             max_age_seconds=max_age_seconds))
            except Exception as exc:
                logger.exception("%s batch item %d failed unexpectedly", _LOG, i)
                results.append(self._error_result(
                    domain=domain,
                    error=f"Unexpected validation error for item {i}: {exc}",
                ))
        return results

    def is_fresh(
        self,
        timestamp_str: str,
        domain: Optional[str] = None,
        max_age_seconds: Optional[int] = None,
    ) -> bool:
        """
        Quick boolean freshness check without building a full validation result.
        Useful for caching or pre-flight guards.
        """
        limit = max_age_seconds or _FRESHNESS_LIMITS.get(
            domain or "", _FRESHNESS_LIMITS["_default"]
        )
        ts = _parse_timestamp(timestamp_str)
        if ts is None:
            return False
        age = (datetime.now(timezone.utc) - ts).total_seconds()
        return 0 <= age <= limit

    def freshness_limit(self, domain: str) -> int:
        """Return the max-age-seconds configured for *domain*."""
        return _FRESHNESS_LIMITS.get(domain, _FRESHNESS_LIMITS["_default"])

    # ------------------------------------------------------------------
    # The five checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_prediction_exists(prediction: Any) -> _CheckResult:
        """Check 1 -- Prediction envelope is non-null and structurally complete."""
        name = "prediction_exists"

        if prediction is None:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message="Prediction is None -- no data was returned by the prediction service.",
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        if not isinstance(prediction, dict):
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=f"Prediction must be a dict, got {type(prediction).__name__}.",
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        if not prediction:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message="Prediction envelope is an empty dict.",
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        missing = _REQUIRED_KEYS - set(prediction.keys())
        if missing:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Prediction envelope is missing required fields: "
                    f"{', '.join(sorted(missing))}."
                ),
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        return _CheckResult(
            name=name, passed=True, level="ok",
            message="Prediction envelope contains all required fields.",
            penalty=0,
        )

    @staticmethod
    def _check_data_freshness(prediction: dict, max_age_seconds: int) -> _CheckResult:
        """Check 2 -- Timestamp is within the domain-specific age limit."""
        name = "data_freshness"
        ts_str = prediction.get("timestamp", "")
        ts = _parse_timestamp(ts_str)

        if ts is None:
            # Timestamp parsing failed -- the timestamp_validity check will report this.
            return _CheckResult(
                name=name, passed=False, level="fail",
                message="Cannot assess freshness: timestamp is not parseable.",
                penalty=_Penalty.FRESH_FAIL,
            )

        age_seconds = (datetime.now(timezone.utc) - ts).total_seconds()

        warn_threshold  = max_age_seconds * _FRESHNESS_WARN_PCT
        stale_threshold = max_age_seconds * 2.0

        if age_seconds > stale_threshold:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Prediction is critically stale: {_fmt_age(age_seconds)} old "
                    f"(limit {_fmt_age(max_age_seconds)}, stale threshold "
                    f"{_fmt_age(stale_threshold)})."
                ),
                penalty=_Penalty.FRESH_STALE,
            )

        if age_seconds > max_age_seconds:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Prediction is stale: {_fmt_age(age_seconds)} old "
                    f"(domain limit is {_fmt_age(max_age_seconds)})."
                ),
                penalty=_Penalty.FRESH_FAIL,
            )

        if age_seconds > warn_threshold:
            return _CheckResult(
                name=name, passed=True, level="warn",
                message=(
                    f"Prediction is approaching its freshness limit: "
                    f"{_fmt_age(age_seconds)} old "
                    f"({int(age_seconds / max_age_seconds * 100)}% of "
                    f"{_fmt_age(max_age_seconds)} limit)."
                ),
                penalty=_Penalty.FRESH_WARN,
            )

        return _CheckResult(
            name=name, passed=True, level="ok",
            message=(
                f"Prediction is fresh: {_fmt_age(age_seconds)} old "
                f"(limit {_fmt_age(max_age_seconds)})."
            ),
            penalty=0,
        )

    @staticmethod
    def _check_source_validity(prediction: dict) -> _CheckResult:
        """Check 3 -- Source tag is a recognised ML or rule-engine identifier."""
        name  = "source_validity"
        source = str(prediction.get("source", "") or "")

        if not source:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message="Prediction has an empty source field.",
                penalty=_Penalty.SOURCE_UNKNOWN,
            )

        if source == "Unavailable":
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    "Source is 'Unavailable' -- no model or rule engine "
                    "produced this prediction."
                ),
                penalty=_Penalty.SOURCE_UNAVAILABLE,
            )

        if source not in _VALID_SOURCES:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=f"Source '{source}' is not a recognised prediction engine.",
                penalty=_Penalty.SOURCE_UNKNOWN,
            )

        if source == "Rule Engine":
            return _CheckResult(
                name=name, passed=True, level="warn",
                message=(
                    "Source is 'Rule Engine' -- no trained ML model is loaded; "
                    "prediction is deterministic but lacks learned generalization."
                ),
                penalty=_Penalty.RULE_ENGINE,
            )

        return _CheckResult(
            name=name, passed=True, level="ok",
            message=f"Source '{source}' is a valid ML prediction engine.",
            penalty=0,
        )

    @staticmethod
    def _check_model_availability(prediction: dict) -> _CheckResult:
        """Check 4 -- Model status indicates a usable prediction was produced."""
        name   = "model_availability"
        status = str(prediction.get("status", "") or "")

        if status == "ok":
            version = prediction.get("model_version", "N/A")
            return _CheckResult(
                name=name, passed=True, level="ok",
                message=f"Model is available and operational (version: {version}).",
                penalty=0,
            )

        if status == "fallback":
            version = prediction.get("model_version", "N/A")
            return _CheckResult(
                name=name, passed=True, level="warn",
                message=(
                    f"Model is in fallback mode (version: {version}) -- "
                    "rule engine was used because no ML model is loaded."
                ),
                penalty=_Penalty.STATUS_FALLBACK,
            )

        if status == "unavailable":
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    "Model is unavailable -- no trained model exists for this domain "
                    "and no rule engine fallback is configured."
                ),
                penalty=_Penalty.STATUS_UNAVAILABLE,
            )

        if status == "error":
            err = prediction.get("error") or "unknown error"
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=f"Prediction service encountered an error: {err}",
                penalty=_Penalty.STATUS_ERROR,
            )

        # Unrecognised status -- treat as a soft failure
        return _CheckResult(
            name=name, passed=False, level="fail",
            message=f"Unrecognised prediction status '{status}'.",
            penalty=_Penalty.STATUS_UNAVAILABLE,
        )

    @staticmethod
    def _check_timestamp_validity(prediction: dict) -> _CheckResult:
        """Check 5 -- Timestamp is parseable ISO-8601 and not in the future."""
        name   = "timestamp_validity"
        ts_str = str(prediction.get("timestamp", "") or "")

        if not ts_str:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message="Prediction is missing a timestamp.",
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        ts = _parse_timestamp(ts_str)
        if ts is None:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Timestamp '{ts_str}' is not a valid ISO-8601 datetime."
                ),
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        now = datetime.now(timezone.utc)

        # Future timestamp (beyond clock-skew tolerance)
        if ts > now + timedelta(seconds=_CLOCK_SKEW_SECONDS):
            drift = (ts - now).total_seconds()
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Timestamp is {drift:.0f}s in the future -- "
                    f"possible clock skew or data corruption."
                ),
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        # Pathologically stale (> 24 hours)
        age_h = (now - ts).total_seconds() / 3600
        if age_h > _MAX_ABSOLUTE_AGE_HOURS:
            return _CheckResult(
                name=name, passed=False, level="fail",
                message=(
                    f"Timestamp is {age_h:.1f} hours old -- "
                    f"exceeds maximum allowed age of {_MAX_ABSOLUTE_AGE_HOURS}h."
                ),
                penalty=_Penalty.TIMESTAMP_BAD,
            )

        return _CheckResult(
            name=name, passed=True, level="ok",
            message=f"Timestamp '{ts_str}' is a valid ISO-8601 datetime.",
            penalty=0,
        )

    # ------------------------------------------------------------------
    # Staleness alert emission
    # ------------------------------------------------------------------

    @staticmethod
    def _emit_staleness_alert(
        check:           "_CheckResult",
        domain:          "Optional[str]",
        prediction:      dict,
        limit_seconds:   int,
    ) -> None:
        """
        Create or auto-resolve an Alert record for prediction freshness failures.

        Rules:
          - check.level == "ok"   ? auto-resolve any open staleness alert for domain.
          - check.level == "warn" ? create a WARNING alert (approaching stale).
          - check.level == "fail" ? create a WARNING alert (stale / critically stale).

        Deduplication: if an unresolved ``model_health`` alert with the same
        ``correlation_id = "staleness__{domain}"`` already exists, no new row is
        written.  This prevents flooding the alerts table on every API poll.

        The method is entirely fire-and-forget ? any exception is swallowed and
        logged so that it never affects the validation result returned to callers.

        A Flask app context is required to access the DB.  The method silently
        returns when called outside one (unit tests, scripts, etc.).
        """
        try:
            # Guard: only run inside a Flask request / app context.
            import flask as _flask
            if not _flask.has_app_context():
                return

            from app.extensions import db
            from app.models.alert import Alert

            corr = f"staleness__{domain or 'unknown'}"

            # Resolve operator_id from request context when available.
            operator_id = "default"
            try:
                from app.utils.tenant import get_operator_id
                operator_id = get_operator_id() or "default"
            except Exception:
                pass

            # ?? ok path: auto-resolve any open staleness alerts ??????????? #
            if check.level == "ok":
                existing = (
                    Alert.query
                    .filter_by(
                        agent_type    = "model_health",
                        correlation_id = corr,
                        is_resolved   = False,
                    )
                    .first()
                )
                if existing:
                    existing.is_resolved    = True
                    existing.resolved_at    = datetime.now(timezone.utc).replace(tzinfo=None)
                    existing.auto_resolved  = True
                    existing.resolution_note = (
                        "Prediction freshness restored ? "
                        "auto-resolved by ValidationService."
                    )
                    db.session.commit()
                    logger.info(
                        "%s auto-resolved staleness alert domain=%s alert_id=%d",
                        _LOG, domain, existing.id,
                    )
                return

            # ?? warn / fail path ??????????????????????????????????????????? #
            # Deduplication: do not insert if an open alert already exists.
            existing = (
                Alert.query
                .filter_by(
                    agent_type    = "model_health",
                    correlation_id = corr,
                    is_resolved   = False,
                )
                .first()
            )
            if existing:
                logger.debug(
                    "%s staleness alert already open domain=%s alert_id=%d ? skipping",
                    _LOG, domain, existing.id,
                )
                return

            # Calculate age from the prediction timestamp.
            ts_str = prediction.get("timestamp", "")
            ts     = _parse_timestamp(ts_str)
            age_s  = (
                (datetime.now(timezone.utc) - ts).total_seconds()
                if ts else 0.0
            )
            age_s = max(0.0, age_s)

            level_label = (
                "Stale Prediction"
                if check.level == "fail"
                else "Prediction Approaching Staleness"
            )
            dom_label = (domain or "Unknown").replace("_", " ").title()
            title = (
                f"{level_label}: {dom_label} "
                f"({_fmt_age(age_s)} old, limit {_fmt_age(limit_seconds)})"
            )

            new_alert = Alert(
                agent_type    = "model_health",
                severity      = "warning",
                title         = title,
                description   = check.message,
                correlation_id = corr,
                operator_id   = operator_id,
                metadata_json = {
                    "domain":             domain,
                    "age_seconds":        round(age_s, 1),
                    "limit_seconds":      limit_seconds,
                    "check_level":        check.level,
                    "confidence_penalty": check.penalty,
                    "prediction_source":  prediction.get("source", ""),
                    "prediction_status":  prediction.get("status", ""),
                },
            )
            db.session.add(new_alert)
            db.session.commit()

            logger.warning(
                "%s staleness alert created  domain=%s  level=%s  "
                "age=%s  limit=%s  id=%d",
                _LOG, domain, check.level,
                _fmt_age(age_s), _fmt_age(limit_seconds),
                new_alert.id,
            )

        except Exception:
            logger.exception(
                "%s failed to emit staleness alert domain=%s", _LOG, domain
            )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _error_result(domain: Optional[str], error: str) -> dict:
        """Return a hard-fail result for unexpected exceptions."""
        return {
            "validated":    False,
            "confidence":   0,
            "domain":       domain,
            "checks":       [],
            "warnings":     [],
            "errors":       [error],
            "validated_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Command Center - per-section validation dashboard
    # ------------------------------------------------------------------

    def build_command_center_validation_status(
        self,
        *,
        domain_predictions: dict[str, Any],
        predictive_insights: list[dict[str, Any]],
        multi_agent_orchestration: dict[str, Any],
        business_impact_simulation: dict[str, Any],
        executive_risk: dict[str, Any],
        generated_at: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Aggregate ValidationService verdicts for each Command Center section.

        Detection, Forecast, Coordination, and Impact each receive a uniform
        status envelope sourced from underlying PredictionService payloads that
        have already passed (or failed) ``validate()``.
        """
        now = datetime.now(timezone.utc)
        sections = [
            self._detection_validation_status(domain_predictions),
            self._forecast_validation_status(domain_predictions, predictive_insights),
            self._coordination_validation_status(
                domain_predictions, multi_agent_orchestration
            ),
            self._impact_validation_status(
                domain_predictions, business_impact_simulation, executive_risk
            ),
        ]
        return {
            "generated_at": generated_at or now.isoformat(),
            "source":       "ValidationService",
            "sections":     sections,
        }

    def _aggregate_section_status(
        self,
        section_id: str,
        section_label: str,
        predictions: list[dict[str, Any]],
        weights: Optional[list[float]] = None,
        extra_warnings: Optional[list[str]] = None,
        source: str = "Prediction Service",
    ) -> dict[str, Any]:
        """Roll up validation dicts from one or more prediction envelopes."""
        now = datetime.now(timezone.utc)
        warnings: list[str] = list(extra_warnings or [])
        validations: list[dict[str, Any]] = []
        timestamps: list[datetime] = []

        for pred in predictions:
            if not isinstance(pred, dict) or not pred:
                continue
            dom = pred.get("domain")
            val = pred.get("validation")
            if not val:
                val = self.validate(pred, domain=dom)
            validations.append(val)
            for w in val.get("warnings") or []:
                if w and w not in warnings:
                    warnings.append(w)
            for e in val.get("errors") or []:
                if e and e not in warnings:
                    warnings.append(e)
            ts = _parse_timestamp(str(pred.get("timestamp") or ""))
            if ts:
                timestamps.append(ts)
            vat = _parse_timestamp(str(val.get("validated_at") or ""))
            if vat:
                timestamps.append(vat)

        if not validations:
            return {
                "section":                 section_id,
                "label":                   section_label,
                "validated":               False,
                "confidence":              0,
                "warnings":                warnings or ["No prediction data available for validation."],
                "last_refresh":            now.isoformat(),
                "data_freshness_seconds":  0,
                "source":                  source,
                "domains_checked":         [],
            }

        wts = weights or [1.0] * len(validations)
        if len(wts) != len(validations):
            wts = [1.0] * len(validations)
        w_sum = sum(wts) or 1.0
        confidence = int(round(
            sum(int(v.get("confidence", 0) or 0) * w for v, w in zip(validations, wts)) / w_sum
        ))
        validated = all(bool(v.get("validated")) for v in validations)
        last_refresh = max(timestamps) if timestamps else now
        freshness = max(0, int((now - last_refresh).total_seconds()))

        domains_checked = [
            (predictions[i].get("domain") or "unknown")
            for i in range(len(predictions))
            if isinstance(predictions[i], dict)
        ]

        return {
            "section":                 section_id,
            "label":                   section_label,
            "validated":               validated,
            "confidence":              max(0, min(100, confidence)),
            "warnings":                warnings,
            "last_refresh":            last_refresh.isoformat(),
            "data_freshness_seconds":  freshness,
            "source":                  source,
            "domains_checked":         domains_checked,
        }

    def _detection_validation_status(
        self, domain_predictions: dict[str, Any]
    ) -> dict[str, Any]:
        domains = list(_CC_DETECTION_WEIGHTS.keys())
        preds = [domain_predictions.get(d) or {"domain": d} for d in domains]
        weights = [_CC_DETECTION_WEIGHTS[d] for d in domains]
        return self._aggregate_section_status(
            "detection", "Detection", preds, weights=weights
        )

    def _forecast_validation_status(
        self,
        domain_predictions: dict[str, Any],
        predictive_insights: list[dict[str, Any]],
    ) -> dict[str, Any]:
        extra: list[str] = []
        heuristic_count = 0
        domain_set: set[str] = set()

        for ins in predictive_insights or []:
            ptype = ins.get("prediction_type") or ""
            dom = _CC_INSIGHT_DOMAIN_MAP.get(ptype)
            origin = ins.get("forecast_origin") or "heuristic"
            is_ml = origin == "ml" or str(ins.get("id", "")).startswith("cong-forecast-")
            if dom:
                domain_set.add(dom)
            if not is_ml:
                heuristic_count += 1

        if heuristic_count and not domain_set:
            extra.append(
                f"{heuristic_count} heuristic forecast(s) use Telemetry Rule Engine - "
                "not ML-validated by PredictionService."
            )
        elif heuristic_count:
            extra.append(
                f"{heuristic_count} heuristic forecast(s) supplement ML domains - "
                "rule-engine projections are not billing-grade predictions."
            )

        if not domain_set and predictive_insights:
            domain_set = set(_CC_INSIGHT_DOMAIN_MAP.values())

        domains = sorted(domain_set)
        preds = [domain_predictions.get(d) or {"domain": d} for d in domains]
        return self._aggregate_section_status(
            "forecast", "Forecast", preds, extra_warnings=extra or None
        )

    def _coordination_validation_status(
        self,
        domain_predictions: dict[str, Any],
        multi_agent_orchestration: dict[str, Any],
    ) -> dict[str, Any]:
        agents = (multi_agent_orchestration or {}).get("agents") or []
        domain_set: set[str] = set()
        for agent in agents:
            if not agent.get("contributing", True):
                continue
            dom = _CC_AGENT_DOMAIN_MAP.get(agent.get("id") or "")
            if dom:
                domain_set.add(dom)
        if not domain_set:
            domain_set = set(_CC_AGENT_DOMAIN_MAP.values())

        domains = sorted(domain_set)
        preds = [domain_predictions.get(d) or {"domain": d} for d in domains]
        return self._aggregate_section_status(
            "coordination", "Coordination", preds
        )

    def _impact_validation_status(
        self,
        domain_predictions: dict[str, Any],
        business_impact_simulation: dict[str, Any],
        executive_risk: dict[str, Any],
    ) -> dict[str, Any]:
        domains = [
            d.get("domain")
            for d in (executive_risk.get("contributing_domains") or [])
            if d.get("domain")
        ]
        if not domains:
            domains = list(_CC_DETECTION_WEIGHTS.keys())
        preds = [domain_predictions.get(d) or {"domain": d} for d in domains]
        weights = [_CC_DETECTION_WEIGHTS.get(d, 0.1) for d in domains]
        extra: list[str] = []
        prov = (business_impact_simulation or {}).get("provenance") or {}
        if prov.get("validated") is False:
            extra.append("Business impact simulation depends on unvalidated upstream predictions.")
        return self._aggregate_section_status(
            "impact", "Impact", preds, weights=weights, extra_warnings=extra or None
        )


# ---------------------------------------------------------------------------
# Command Center section maps (mirror command_center_service weights)
# ---------------------------------------------------------------------------

_CC_DETECTION_WEIGHTS: dict[str, float] = {
    "fraud":           0.30,
    "tower_failure":   0.25,
    "congestion":      0.20,
    "revenue_leakage": 0.15,
    "churn":           0.10,
}

_CC_INSIGHT_DOMAIN_MAP: dict[str, str] = {
    "ran_congestion":             "congestion",
    "latency_qos":                "tower_failure",
    "subscriber_dissatisfaction": "churn",
    "sla_financial":              "revenue_leakage",
    "escalation_velocity":        "fraud",
    "churn_acceleration":         "churn",
    "operations_backlog":         "tower_failure",
    "qos_trajectory":             "tower_failure",
}

_CC_AGENT_DOMAIN_MAP: dict[str, str] = {
    "network_stability": "tower_failure",
    "qos_intelligence":  "tower_failure",
    "churn_prevention":  "churn",
    "revenue_assurance": "revenue_leakage",
    "fraud_intelligence": "fraud",
    "sla_compliance":    "revenue_leakage",
}

# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _parse_timestamp(ts_str: str) -> Optional[datetime]:
    """
    Parse an ISO-8601 timestamp string.
    Returns a timezone-aware datetime, or None on any failure.
    Supports both 'Z' suffix and '+HH:MM' offset.
    """
    if not ts_str:
        return None
    # Python 3.11+ fromisoformat handles 'Z'; earlier versions do not.
    normalised = ts_str.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalised)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _fmt_age(seconds: float) -> str:
    """Format a duration in seconds as a human-readable string."""
    seconds = float(seconds)
    if seconds < 60:
        return f"{seconds:.0f}s"
    if seconds < 3600:
        return f"{seconds / 60:.1f}m"
    return f"{seconds / 3600:.1f}h"


# ---------------------------------------------------------------------------
# Module-level accessor
# ---------------------------------------------------------------------------

def get_validation_service() -> ValidationService:
    """Return the process-wide ValidationService singleton."""
    return ValidationService()
