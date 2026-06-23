# -*- coding: utf-8 -*-
"""
prediction_service
==================
Centralised business-intelligence prediction layer for TelCortex AI.

Every BI prediction in the platform flows through this module so that model
loading, versioning, logging, confidence reporting, and error handling live
in exactly one place.

Public API (singleton)
----------------------
    from app.services.prediction_service import get_prediction_service

    svc = get_prediction_service()
    svc.predict_churn(subscriber_id, operator_id)
    svc.predict_fraud(cdr_features, entity_id, operator_id)
    svc.predict_congestion(tower_id, operator_id, horizon_hours)
    svc.predict_revenue_leakage(cdr_features, entity_id, operator_id)
    svc.predict_tower_failure(tower_id, operator_id)

Standard response envelope
--------------------------
Every method returns a dict that always contains at minimum:

    {
        "probability":    0.87,          # float  [0.0, 1.0]
        "risk_level":     "HIGH",        # str    LOW | MEDIUM | HIGH | CRITICAL
        "source":         "XGBoost",     # str    XGBoost | Prophet | Ensemble |
                                         #        Rule Engine | Unavailable
        "confidence":     91,            # int    [0, 100]
        "timestamp":      "2026-...",    # str    ISO-8601 UTC
        "model_version":  "xgboost_v25", # str    registry version or rule_engine_v1
        "domain":         "churn",       # str    which predictor produced this
        "status":         "ok"           # str    ok | fallback | unavailable | error
    }

Additional domain-specific keys are nested under "details".

Architecture notes
------------------
* Singleton -- one instance per Python process; thread-safe double-checked lock.
* Load-once -- each domain model loads from disk on first call and stays cached
  in RAM. Call warm_up() at app startup, reload(domain) after a retrain.
* Three tiers of prediction:
    1. ML model (XGBoost / Prophet) -- preferred; source = "XGBoost" / "Prophet"
                                       / "Ensemble (XGBoost + Prophet)"
    2. Rule Engine -- deterministic telecom heuristics; source = "Rule Engine"
    3. Unavailable -- no model and no meaningful rule possible; status = "unavailable"
* Graceful degradation -- a missing or corrupt model silently falls back to the
  rule engine; unexpected exceptions are caught, logged, and returned as
  status = "error". Nothing ever propagates to callers.
* DB / Flask context -- churn and congestion feature extraction requires an
  active Flask app context (same as the existing scoring services).
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)

_LOG = "[PREDICT]"

# ---------------------------------------------------------------------------
# Response constants
# ---------------------------------------------------------------------------

class _RiskLevel:
    LOW      = "LOW"
    MEDIUM   = "MEDIUM"
    HIGH     = "HIGH"
    CRITICAL = "CRITICAL"


class _Status:
    OK          = "ok"
    FALLBACK    = "fallback"
    UNAVAILABLE = "unavailable"
    ERROR       = "error"


class _Source:
    XGBOOST   = "XGBoost"
    PROPHET   = "Prophet"
    ENSEMBLE  = "Ensemble (XGBoost + Prophet)"
    RULE      = "Rule Engine"
    NONE      = "Unavailable"


# ---------------------------------------------------------------------------
# Standard response builder
# ---------------------------------------------------------------------------

def _build_response(
    domain: str,
    probability: float,
    risk_level: str,
    source: str,
    confidence_pct: int,
    model_version: str,
    status: str = _Status.OK,
    details: Optional[dict] = None,
    drivers: Optional[list] = None,
    error: Optional[str] = None,
) -> dict:
    """Construct the standard prediction response envelope.

    ``confidence_pct`` is an integer in [0, 100].
    ``probability`` is clamped to [0.0, 1.0].
    """
    prob = float(max(0.0, min(1.0, probability)))
    return {
        # ---- required fields (exact format specified by product) ----
        "probability":    round(prob, 4),
        "risk_level":     risk_level,
        "source":         source,
        "confidence":     int(max(0, min(100, confidence_pct))),
        "timestamp":      datetime.now(timezone.utc).isoformat(),
        "model_version":  model_version,
        # ---- metadata ----
        "domain":         domain,
        "status":         status,
        "details":        details or {},
        "drivers":        drivers or [],
        "error":          error,
    }


def _prob_to_risk_level(prob: float, low: float = 0.35,
                        medium: float = 0.55, high: float = 0.75) -> str:
    """Map a probability to a risk level string using caller-supplied thresholds."""
    if prob >= high:
        return _RiskLevel.CRITICAL
    if prob >= medium:
        return _RiskLevel.HIGH
    if prob >= low:
        return _RiskLevel.MEDIUM
    return _RiskLevel.LOW


def _boundary_confidence(prob: float) -> int:
    """Confidence as distance from the 0.5 decision boundary, scaled to 0-100."""
    return int(round(min(100.0, abs(prob - 0.5) * 200)))


# ---------------------------------------------------------------------------
# Cached model handle (internal)
# ---------------------------------------------------------------------------

@dataclass
class _LoadedModel:
    model:       Any
    version:     str
    source_tag:  str                         # one of _Source constants
    loaded_at:   float = field(default_factory=time.time)
    explainer:   Any   = None               # ChurnExplainer ? churn domain only


# ---------------------------------------------------------------------------
# Built-in Rule Engines
# Each returns (probability, confidence_pct, drivers, version_tag)
# ---------------------------------------------------------------------------

class _FraudRuleEngine:
    """
    Additive heuristic fraud scorer identical to FraudDetectionAgent.

    Input ``cdr`` dict keys (all optional; missing = 0 / None):
        callee_number, duration, billing_amount, signal_strength,
        is_international, call_type, data_usage_mb
    Profile keys (optional, nested under "profile"):
        total_records, international_call_ratio, avg_call_duration,
        anomaly_count, frequent_towers
    """

    VERSION = "rule_engine_v1"

    _PREMIUM_PREFIXES = ("+900", "+976", "+809", "+284", "+649")
    _RATE_PER_SEC_THRESHOLD = 0.10
    _RAPID_DURATION  = 15
    _LONG_DURATION   = 7200
    _WEAK_SIGNAL     = -95.0
    _BYPASS_RATIO    = 0.005

    def score(self, cdr: dict, profile: dict) -> tuple[float, int, list[str]]:
        risk = 0.0
        findings: list[str] = []

        callee     = str(cdr.get("callee_number", "") or "")
        duration   = float(cdr.get("duration", 0) or 0)
        billing    = float(cdr.get("billing_amount", 0) or 0)
        signal     = float(cdr.get("signal_strength", -70) or -70)
        intl       = bool(cdr.get("is_international", False))
        call_type  = str(cdr.get("call_type", "voice") or "voice").lower()

        # Rule 1: premium-rate destination
        if any(callee.startswith(p) for p in self._PREMIUM_PREFIXES):
            risk += 45
            findings.append(f"Premium-rate callee prefix detected: {callee[:6]}")

        # Rule 2: extremely high per-second billing rate
        if duration > 0 and billing > 0 and (billing / duration) > self._RATE_PER_SEC_THRESHOLD:
            risk += 25
            findings.append(f"Anomalous billing rate: ${billing/duration:.4f}/sec")

        # Rule 3: suspiciously short voice call (robocall / dialler pattern)
        if call_type == "voice" and 0 < duration < self._RAPID_DURATION:
            risk += 15
            findings.append(f"Rapid short call: {duration:.0f}s (threshold {self._RAPID_DURATION}s)")

        # Rule 4: abnormally long call
        if duration > self._LONG_DURATION:
            risk += 20
            findings.append(f"Abnormal call duration: {duration/3600:.1f}h")

        # Rule 5: weak signal + international (SIM-box indicator)
        if signal < self._WEAK_SIGNAL and intl:
            risk += 15
            findings.append(f"Weak signal ({signal:.0f} dBm) on international call")

        # Rule 6: international bypass (near-zero billing)
        if intl and duration > 0 and billing < duration * self._BYPASS_RATIO:
            risk += 20
            findings.append("Potential bypass fraud: near-zero billing on international call")

        # Rule 7-9: profile-based deviations
        total_rec = int(profile.get("total_records", 0) or 0)
        if total_rec >= 3:
            intl_ratio = float(profile.get("international_call_ratio", 0) or 0)
            if intl and intl_ratio < 0.05:
                risk += 15
                findings.append("Sudden international usage (baseline < 5%)")

            avg_dur = float(profile.get("avg_call_duration", 0) or 0)
            freq_towers = set(profile.get("frequent_towers") or [])
            tower = str(cdr.get("cell_tower_id", "") or "")
            if tower and tower not in freq_towers and avg_dur > 0 and duration > avg_dur * 4:
                risk += 10
                findings.append("Unfamiliar tower with extended call duration")

            if int(profile.get("anomaly_count", 0) or 0) >= 5:
                risk += 10
                findings.append("High cumulative anomaly count (>=5)")

        risk = min(100.0, risk)
        prob = round(risk / 100.0, 4)
        conf = int(round(min(95, 60 + risk / 2)))
        return prob, conf, findings


class _RevenuLeakageRuleEngine:
    """
    Billing-gap heuristic identical to RevenueLeakageAgent.

    Input ``cdr`` dict keys:
        call_type, duration, billing_amount, data_usage_mb,
        is_international, status
    """

    VERSION = "rule_engine_v1"

    _VOICE_RATE   = 0.015   # $/sec
    _DATA_RATE    = 0.008   # $/MB
    _SMS_RATE     = 0.10    # $ flat
    _INTL_MULT    = 3.5
    _ZERO_THRESH  = 0.01

    def score(self, cdr: dict, profile: dict) -> tuple[float, int, list[str]]:
        risk = 0.0
        findings: list[str] = []

        call_type  = str(cdr.get("call_type", "voice") or "voice").lower()
        duration   = float(cdr.get("duration", 0) or 0)
        billing    = float(cdr.get("billing_amount", 0) or 0)
        data_mb    = float(cdr.get("data_usage_mb", 0) or 0)
        intl       = bool(cdr.get("is_international", False))
        status     = str(cdr.get("status", "completed") or "completed").lower()

        mult = self._INTL_MULT if intl else 1.0

        # Rule 1: non-completed call charged with trivial duration
        if status != "completed" and billing > 0 and duration < 5:
            risk += 10
            findings.append("Non-completed call with billing on <5s duration")

        # Rules 2-4: underbilling vs expected tariff
        if call_type == "voice" and duration > 0:
            expected = duration * self._VOICE_RATE * mult
            if expected > 0 and billing < expected * 0.5 and billing < expected - 1.0:
                risk += 35
                findings.append(
                    f"Voice underbilling: billed ${billing:.3f}, expected ${expected:.3f}"
                )

        elif call_type == "data" and data_mb > 0:
            expected = data_mb * self._DATA_RATE * mult
            if expected > 0 and billing < expected * 0.5 and billing < expected - 0.5:
                risk += 30
                findings.append(
                    f"Data underbilling: billed ${billing:.3f}, expected ${expected:.3f}"
                )

        elif call_type == "sms":
            expected = self._SMS_RATE * mult
            if billing < expected * 0.3:
                risk += 15
                findings.append(
                    f"SMS underbilling: billed ${billing:.3f}, expected ${expected:.3f}"
                )

        # Rule 5: international with near-zero billing
        if intl and billing < self._ZERO_THRESH and duration > 30:
            risk += 40
            findings.append("Zero-rated international call ? potential bypass")

        # Rule 6: completed call, zero billing, long duration
        if billing < self._ZERO_THRESH and duration > 60 and status == "completed":
            risk += 20
            findings.append("Completed long call with zero billing (mediation gap?)")

        # Rules 7-8: profile-based anomalies
        avg_bill = float(profile.get("avg_billing_amount", 0) or 0)
        if avg_bill > 0:
            ratio = billing / avg_bill
            if ratio > 5 and billing > 5:
                risk += 15
                findings.append(f"Billing spike: {ratio:.1f}x subscriber average")
            elif ratio < 0.1 and avg_bill > 1 and duration > 60:
                risk += 10
                findings.append(f"Billing collapse: {ratio:.2f}x subscriber average")

        risk = min(100.0, risk)
        prob = round(risk / 100.0, 4)
        conf = int(round(min(95, 60 + risk / 1.8)))
        return prob, conf, findings


class _TowerFailureRuleEngine:
    """
    Heuristic tower-failure probability estimator from live network metrics.

    Input ``metrics`` dict keys (all optional):
        signal_strength_dbm, drop_rate, packet_loss_pct, latency_ms,
        connection_failures_1h, utilization_pct, last_maintenance_days
    """

    VERSION = "rule_engine_v1"

    def score(self, metrics: dict) -> tuple[float, int, list[str]]:
        risk = 0.0
        findings: list[str] = []

        signal    = float(metrics.get("signal_strength_dbm", -70) or -70)
        drop      = float(metrics.get("drop_rate", 0) or 0)
        pkt_loss  = float(metrics.get("packet_loss_pct", 0) or 0)
        latency   = float(metrics.get("latency_ms", 0) or 0)
        failures  = int(metrics.get("connection_failures_1h", 0) or 0)
        util      = float(metrics.get("utilization_pct", 0) or 0)
        maint     = float(metrics.get("last_maintenance_days", 0) or 0)

        if signal < -100:
            risk += 30
            findings.append(f"Critical signal degradation: {signal:.0f} dBm")
        elif signal < -90:
            risk += 15
            findings.append(f"Weak signal: {signal:.0f} dBm")

        if drop > 0.15:
            risk += 25
            findings.append(f"High call drop rate: {drop*100:.1f}%")
        elif drop > 0.08:
            risk += 12
            findings.append(f"Elevated drop rate: {drop*100:.1f}%")

        if pkt_loss > 5.0:
            risk += 20
            findings.append(f"High packet loss: {pkt_loss:.1f}%")
        elif pkt_loss > 2.0:
            risk += 8
            findings.append(f"Elevated packet loss: {pkt_loss:.1f}%")

        if latency > 200:
            risk += 15
            findings.append(f"Severe latency: {latency:.0f} ms")
        elif latency > 100:
            risk += 7
            findings.append(f"High latency: {latency:.0f} ms")

        if failures > 10:
            risk += 20
            findings.append(f"Frequent connection failures: {failures}/hour")
        elif failures > 5:
            risk += 10
            findings.append(f"Connection failures: {failures}/hour")

        if util > 90:
            risk += 15
            findings.append(f"Near-capacity utilization: {util:.0f}%")
        elif util > 80:
            risk += 7
            findings.append(f"High utilization: {util:.0f}%")

        if maint > 180:
            risk += 10
            findings.append(f"Overdue maintenance: {maint:.0f} days since last service")

        # Compound: multiple bad signals together
        bad_signals = sum([signal < -90, drop > 0.08, pkt_loss > 2, latency > 100])
        if bad_signals >= 3:
            risk += 15
            findings.append("Multiple simultaneous degradation indicators")

        risk = min(100.0, risk)
        prob = round(risk / 100.0, 4)
        conf = int(round(min(90, 55 + risk / 1.5)))
        return prob, conf, findings


class _CustomerExperienceRuleEngine:
    """
    Additive heuristic customer-experience scorer.

    Preserves the exact scoring logic that was previously inside
    CustomerExperienceAgent.rule_based_analysis(), making it available as a
    centralised, reusable rule engine ? identical to the pattern used by
    _FraudRuleEngine and _RevenuLeakageRuleEngine.

    Input ``cdr`` dict keys (all optional):
        call_quality_score, status, duration_seconds,
        billing_amount, call_type, signal_strength

    Input ``profile`` dict keys (all optional; used when total_records >= 3):
        total_records, avg_quality_score, dropped_call_ratio,
        anomaly_count, avg_billing_amount, risk_score_avg

    Input ``thresholds`` dict keys (all optional ? fall back to class defaults):
        csat_high, csat_low, churn_risk_history,
        repeat_incident, high_value_billing

    Returns:
        (probability, confidence_pct, cx_score, churn_risk, findings, recommendations)
        probability     float  [0.0, 1.0]
        confidence_pct  int    [0, 95]
        cx_score        float  [0, 100]   higher = better experience
        churn_risk      str    "low" | "medium" | "high"
        findings        list[str]
        recommendations list[str]
    """

    VERSION = "cx_rule_engine_v1"

    # Default configurable thresholds (can be overridden per call)
    _CSAT_HIGH          = 4.0
    _CSAT_LOW           = 2.5
    _REPEAT_INCIDENT    = 4
    _HIGH_VALUE_BILLING = 5.0
    _DROP_RATIO_MEDIUM  = 0.15
    _DROP_RATIO_HIGH    = 0.25
    _QUALITY_DELTA      = 1.2
    _WEAK_SIGNAL        = -90.0
    _SHORT_VOICE_DUR    = 10
    _MIN_PROFILE_RECS   = 3

    def score(
        self,
        cdr: dict,
        profile: Optional[dict] = None,
        thresholds: Optional[dict] = None,
    ) -> tuple:
        th = thresholds or {}
        csat_high     = float(th.get("csat_high",          self._CSAT_HIGH))
        csat_low      = float(th.get("csat_low",           self._CSAT_LOW))
        repeat_inc    = int(th.get("repeat_incident",       self._REPEAT_INCIDENT))
        hv_billing    = float(th.get("high_value_billing",  self._HIGH_VALUE_BILLING))

        risk  = 0.0
        findings: list[str] = []
        recommendations: list[str] = []
        churn_risk = "low"

        quality   = float(cdr.get("call_quality_score") or 3.0)
        status    = str(cdr.get("status", "completed") or "completed").lower()
        duration  = float(cdr.get("duration_seconds") or 0)
        billing   = float(cdr.get("billing_amount") or 0.0)
        call_type = str(cdr.get("call_type", "voice") or "voice").lower()
        signal    = float(cdr.get("signal_strength") or -70.0)

        # -- Base CX score (0-100, higher is better) -----------------------
        cx_score = round(min(100.0, quality * 20), 1)

        # Rule 1: service quality gate
        if quality >= csat_high:
            findings.append(
                f"Satisfactory service quality ({quality}/5.0) - positive experience"
            )
        elif quality >= csat_low:
            risk      += 20
            cx_score   = max(cx_score - 10, 0)
            findings.append(
                f"Borderline service quality ({quality}/5.0) - experience at risk"
            )
            recommendations.append(
                "Monitor this subscriber for further quality degradation"
            )
        else:
            risk       += 40
            cx_score    = max(cx_score - 20, 0)
            churn_risk  = "medium"
            findings.append(
                f"Poor service quality ({quality}/5.0) - customer dissatisfied"
            )
            recommendations.append(
                "Proactive outreach recommended to prevent churn"
            )

        # Rule 2: dropped / failed call
        if status == "dropped":
            risk      += 25
            cx_score   = max(cx_score - 25, 0)
            churn_risk = "medium" if churn_risk == "low" else churn_risk
            findings.append(
                f"Dropped call ({duration:.0f}s) - direct negative impact on satisfaction"
            )
            recommendations.append(
                "Trigger proactive apology/credit notification to subscriber"
            )
        elif status == "failed":
            risk      += 20
            cx_score   = max(cx_score - 20, 0)
            churn_risk = "medium" if churn_risk == "low" else churn_risk
            findings.append("Call setup failure - subscriber unable to complete communication")
            recommendations.append(
                "Check capacity and coverage at subscriber's serving tower"
            )

        # Rule 3: high-value subscriber amplifier
        is_high_value = billing >= hv_billing
        if is_high_value and risk > 20:
            risk += 15
            findings.append(
                f"High-value subscriber (billing ${billing:.2f}) experiencing degraded service"
            )
            recommendations.append(
                "Escalate to premium support - revenue retention priority"
            )

        # Rule 4: weak signal + poor quality
        if signal < self._WEAK_SIGNAL and quality < csat_low:
            risk += 10
            findings.append(
                f"Weak signal ({signal:.0f} dBm) correlated with poor quality"
                f" - coverage gap likely"
            )
            recommendations.append(
                "Evaluate network investment in this coverage zone"
            )

        # Rule 5: very short frustration hang-up
        if call_type == "voice" and duration < self._SHORT_VOICE_DUR and quality < csat_low:
            risk += 10
            findings.append(
                "Very short call with poor quality - possible frustration hang-up"
            )
            recommendations.append(
                "Check for persistent coverage issues at this location"
            )

        # -- Profile-based rules (require history) -------------------------
        prof = profile or {}
        has_profile = int(prof.get("total_records") or 0) >= self._MIN_PROFILE_RECS

        if has_profile:
            avg_q       = float(prof.get("avg_quality_score") or 3.0)
            drop_ratio  = float(prof.get("dropped_call_ratio") or 0.0)
            anomaly_cnt = int(prof.get("anomaly_count") or 0)
            avg_billing = float(prof.get("avg_billing_amount") or 0.0)
            risk_avg    = float(prof.get("risk_score_avg") or 0.0)

            # Rule 6: personal quality degradation
            quality_delta = avg_q - quality
            if quality_delta > self._QUALITY_DELTA:
                risk      += 12
                cx_score   = max(cx_score - 10, 0)
                findings.append(
                    f"Quality {quality_delta:.1f} pts below this subscriber's average "
                    f"({avg_q:.1f} -> {quality:.1f}) - personal degradation event"
                )
                recommendations.append(
                    "Send proactive service credit or apology message"
                )

            # Rule 7: chronic high drop rate
            if drop_ratio > self._DROP_RATIO_MEDIUM:
                risk      += 15
                churn_risk = (
                    "high" if drop_ratio > self._DROP_RATIO_HIGH else "medium"
                )
                findings.append(
                    f"Subscriber historical drop rate {drop_ratio:.1%} - "
                    f"chronic experience issue driving churn risk"
                )
                recommendations.append(
                    "Prioritise coverage improvement for this subscriber's area"
                )

            # Rule 8: repeat incident threshold
            if anomaly_cnt >= repeat_inc:
                risk      += 10
                churn_risk = "high"
                findings.append(
                    f"Subscriber flagged {anomaly_cnt} times - "
                    f"sustained poor experience, high churn likelihood"
                )
                recommendations.append("Assign dedicated retention case worker")

            # Rule 9: high-value with elevated historical risk
            if avg_billing >= hv_billing and risk_avg > 40:
                risk      += 10
                churn_risk = "high"
                findings.append(
                    f"High-spend subscriber (avg ${avg_billing:.2f}) with elevated "
                    f"risk history - premium revenue at risk"
                )
                recommendations.append(
                    "Immediate premium retention intervention required"
                )

        # -- Normalise -------------------------------------------------------
        risk       = min(100.0, risk)
        prob       = round(risk / 100.0, 4)
        conf_pct   = int(round(min(95, 60 + risk / 2)))
        cx_score   = round(max(0.0, min(100.0, cx_score)), 1)

        return prob, conf_pct, cx_score, churn_risk, findings, recommendations


# ---------------------------------------------------------------------------
# PredictionService
# ---------------------------------------------------------------------------

class PredictionService:
    """
    Process-wide singleton. All five predict_*() methods produce the same
    response envelope regardless of whether an ML model or a rule engine
    answered the query.
    """

    # -- singleton plumbing --------------------------------------------------
    _instance: "PredictionService | None" = None
    _singleton_lock = threading.Lock()

    def __new__(cls) -> "PredictionService":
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
        self._cache_lock = threading.RLock()
        self._cache: dict[str, Optional[_LoadedModel]] = {}

        # Built-in rule engines (always available, no training required)
        self._fraud_rules   = _FraudRuleEngine()
        self._revenue_rules = _RevenuLeakageRuleEngine()
        self._tower_rules   = _TowerFailureRuleEngine()
        self._cx_rules      = _CustomerExperienceRuleEngine()

        self._ready = True
        logger.info("%s PredictionService singleton created", _LOG)

    # -- lifecycle -----------------------------------------------------------

    def warm_up(self) -> dict:
        """
        Eagerly load all domain ML models into memory.
        Safe to call once at Flask app startup. Never raises.
        """
        logger.info("%s warm_up() starting", _LOG)
        summary: dict[str, dict] = {}
        for domain in ("churn", "congestion", "fraud", "revenue_leakage", "tower_failure", "customer_experience"):
            try:
                handle = self._get_ml_model(domain)
                summary[domain] = {
                    "loaded":  handle is not None,
                    "version": handle.version if handle else None,
                    "source":  handle.source_tag if handle else _Source.NONE,
                }
            except Exception:
                logger.exception("%s warm_up failed for domain=%s", _LOG, domain)
                summary[domain] = {"loaded": False}
        logger.info("%s warm_up() complete: %s", _LOG, summary)
        return summary

    def reload(self, domain: str) -> bool:
        """
        Evict the cached ML model for *domain* and reload from disk immediately.
        Returns True when a fresh model was found and loaded.
        Call this after POST /api/{domain}/retrain completes.
        """
        with self._cache_lock:
            self._cache.pop(domain, None)
        handle = self._get_ml_model(domain)
        logger.info(
            "%s reload domain=%s -> %s",
            _LOG, domain, handle.version if handle else "none (rule engine active)",
        )
        return handle is not None

    def status(self) -> dict:
        """Health snapshot of cached models (suitable for /api/health endpoints)."""
        with self._cache_lock:
            return {
                dom: {
                    "loaded":     True,
                    "version":    h.version,
                    "source":     h.source_tag,
                    "loaded_at":  datetime.utcfromtimestamp(h.loaded_at).isoformat() + "Z",
                } if h else {"loaded": False}
                for dom, h in self._cache.items()
            }

    # -- public predict API --------------------------------------------------

    def predict_churn(
        self,
        subscriber_id: str,
        operator_id: str = "default",
    ) -> dict:
        """
        Predict churn probability for one subscriber.

        Requires an active Flask app context (uses ORM feature extraction).
        Falls back to risk_score_avg / 100 when no ML model is loaded.

        Returns standard envelope; ``details`` contains:
            subscriber_id, operator_id, retention_action
        """
        t0 = time.time()
        domain = "churn"

        # -- attempt ML prediction --
        handle = self._get_ml_model(domain)
        if handle is not None:
            try:
                from app.ml.churn_features import extract_features
                from app.ml.base_model import BaseChurnModel

                feat_vec, raw_vals = extract_features(subscriber_id, operator_id)
                prob = float(handle.model.predict_proba(feat_vec.reshape(1, -1))[0])
                risk_level = _prob_to_risk_level(prob, 0.35, 0.55, 0.75)
                conf = _boundary_confidence(prob)
                action = BaseChurnModel.recommend_retention_action(prob, raw_vals)

                # ?? SHAP explainability ???????????????????????????????????? #
                top_reasons: list[dict] = []
                explanation: dict = {"method": "unavailable", "confidence": 0.0, "top_reasons": []}
                drivers: list[str] = []

                if handle.explainer is not None:
                    try:
                        tier = BaseChurnModel.predict_risk_tier(prob)
                        expl = handle.explainer.explain_full(feat_vec, prob, tier, top_n=5)
                        method = expl.get("method", "unavailable")
                        raw_drivers = expl.get("top_drivers") or []

                        # Normalise raw SHAP values ? 0-100 relative-impact percentage
                        total_abs = sum(abs(float(d.get("impact", 0.0))) for d in raw_drivers)
                        for drv in raw_drivers[:5]:
                            raw_impact = abs(float(drv.get("impact", 0.0)))
                            impact_pct = (
                                int(round(raw_impact / total_abs * 100))
                                if total_abs > 0 else 0
                            )
                            if impact_pct > 0:
                                top_reasons.append({
                                    "feature": drv["feature"],
                                    "impact":  impact_pct,
                                })

                        explanation = {
                            "method":      method,
                            "confidence":  float(expl.get("confidence", 0.0)),
                            "top_reasons": top_reasons,
                        }
                        # Human-readable form for the `drivers` field (shown in all UI consumers)
                        drivers = [
                            f"{r['feature'].replace('_', ' ')}: {r['impact']}% impact"
                            for r in top_reasons
                        ]
                        logger.info(
                            "%s churn SHAP method=%s top=%s expl_conf=%.3f",
                            _LOG, method,
                            top_reasons[0]["feature"] if top_reasons else "none",
                            explanation["confidence"],
                        )
                    except Exception:
                        logger.exception(
                            "%s churn SHAP call failed ? prediction unaffected", _LOG
                        )

                logger.info(
                    "%s churn ML -- subscriber=%s prob=%.4f level=%s ver=%s shap=%s (%.3fs)",
                    _LOG, subscriber_id, prob, risk_level, handle.version,
                    explanation["method"], time.time() - t0,
                )
                return _build_response(
                    domain=domain,
                    probability=prob,
                    risk_level=risk_level,
                    source=handle.source_tag,
                    confidence_pct=conf,
                    model_version=handle.version,
                    status=_Status.OK,
                    drivers=drivers,
                    details={
                        "subscriber_id":    subscriber_id,
                        "operator_id":      operator_id,
                        "retention_action": action,
                        "top_reasons":      top_reasons,
                        "explanation":      explanation,
                    },
                )
            except Exception as exc:
                logger.exception("%s churn ML failed for %s", _LOG, subscriber_id)
                return self._error(domain, exc, {"subscriber_id": subscriber_id})

        # -- no ML model: rule-based fallback using subscriber profile --
        try:
            from app.models.subscriber_profile import SubscriberProfile

            profile = SubscriberProfile.query.filter_by(
                subscriber_id=subscriber_id, operator_id=operator_id
            ).first()
            risk_avg = float((profile.risk_score_avg if profile else None) or 0)
            prob = round(min(1.0, risk_avg / 100.0), 4)
            risk_level = _prob_to_risk_level(prob, 0.25, 0.50, 0.75)

            logger.info(
                "%s churn fallback -- subscriber=%s prob=%.4f (risk_avg=%.1f) (%.3fs)",
                _LOG, subscriber_id, prob, risk_avg, time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=prob,
                risk_level=risk_level,
                source=_Source.RULE,
                confidence_pct=max(30, _boundary_confidence(prob)),
                model_version="rule_engine_v1",
                status=_Status.FALLBACK,
                details={
                    "subscriber_id": subscriber_id,
                    "operator_id":   operator_id,
                    "note": "No ML model loaded; using normalized risk_score_avg.",
                },
            )
        except Exception as exc:
            return self._error(domain, exc, {"subscriber_id": subscriber_id})

    def predict_fraud(
        self,
        cdr_features: Optional[dict] = None,
        entity_id: Optional[str] = None,
        operator_id: str = "default",
    ) -> dict:
        """
        Predict fraud probability for a CDR or subscriber entity.

        ``cdr_features`` dict keys (see _FraudRuleEngine docstring).
        Falls back to the built-in rule engine when no ML model is loaded.

        Returns standard envelope; ``details`` contains:
            entity_id, operator_id
        ``drivers`` contains human-readable findings from the rule engine.
        """
        t0 = time.time()
        domain = "fraud"
        cdr  = cdr_features or {}
        prof = cdr.get("profile") or {}

        # -- attempt ML prediction --
        handle = self._get_ml_model(domain)
        if handle is not None:
            try:
                vec  = self._dict_to_vector(handle, cdr)
                prob = self._proba_from_handle(handle, vec)
                risk_level = _prob_to_risk_level(prob)
                conf = _boundary_confidence(prob)
                logger.info(
                    "%s fraud ML -- entity=%s prob=%.4f level=%s ver=%s (%.3fs)",
                    _LOG, entity_id, prob, risk_level, handle.version, time.time() - t0,
                )
                return _build_response(
                    domain=domain,
                    probability=prob,
                    risk_level=risk_level,
                    source=handle.source_tag,
                    confidence_pct=conf,
                    model_version=handle.version,
                    status=_Status.OK,
                    details={"entity_id": entity_id, "operator_id": operator_id},
                )
            except Exception as exc:
                logger.exception("%s fraud ML failed for entity=%s", _LOG, entity_id)
                return self._error(domain, exc, {"entity_id": entity_id})

        # -- rule engine fallback --
        try:
            prob, conf, findings = self._fraud_rules.score(cdr, prof)
            risk_level = _prob_to_risk_level(prob)
            logger.info(
                "%s fraud rules -- entity=%s prob=%.4f level=%s (%.3fs)",
                _LOG, entity_id, prob, risk_level, time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=prob,
                risk_level=risk_level,
                source=_Source.RULE,
                confidence_pct=conf,
                model_version=_FraudRuleEngine.VERSION,
                status=_Status.FALLBACK,
                drivers=findings,
                details={"entity_id": entity_id, "operator_id": operator_id},
            )
        except Exception as exc:
            return self._error(domain, exc, {"entity_id": entity_id})

    def predict_congestion(
        self,
        tower_id: str,
        operator_id: str = "default",
        horizon_hours: int = 4,
    ) -> dict:
        """
        Forecast tower congestion probability over ``horizon_hours``.

        Blends XGBoost (global, 60%) + Prophet (per-tower, 40%) when both
        models are available. Degrades gracefully through XGBoost-only,
        Prophet-only, and a deterministic utilization-decay rule.

        Returns standard envelope; ``details`` contains:
            tower_id, operator_id, horizon_hours,
            current_utilization, predicted_utilization
        ``drivers`` contains top XGBoost feature contributions when available.
        """
        t0 = time.time()
        domain = "congestion"

        try:
            from app.ml.congestion.features import (
                extract_live_features,
                get_utilization_series,
                congestion_probability_from_utilization,
            )
            from app.ml.congestion import registry as _cong_reg

            feat_vec, raw_vals = extract_live_features(tower_id, operator_id)
            current_util = float(raw_vals.get("utilization_pct", 0.0))

            # -- XGBoost --
            xgb_handle = self._get_ml_model(domain)
            xgb_util: Optional[float] = None
            _xgb_raw_drivers: list = []        # raw explain_prediction() output (kept for fallback)
            if xgb_handle is not None and xgb_handle.model.is_fitted():
                try:
                    xgb_util        = xgb_handle.model.predict_utilization(feat_vec)
                    _xgb_raw_drivers = xgb_handle.model.explain_prediction(feat_vec, top_n=10)
                except Exception:
                    logger.exception("%s congestion XGBoost predict failed tower=%s",
                                     _LOG, tower_id)

            # -- Prophet (via ProphetFitCache ? no refit on every request) --
            # The cache keeps a fitted ProphetCongestionForecaster per tower in
            # memory.  It calls forecast_only() (~50 ms) on cache hits and
            # fit_and_forecast() (~5-20 s) only on cache miss or when the
            # configured staleness thresholds are exceeded.
            prophet_peak: Optional[float] = None
            prophet_conf  = 0.0
            prophet_ver: Optional[str] = None
            try:
                from app.ml.congestion.prophet_cache import get_prophet_cache

                # Resolve the version label from disk registry (file listing only,
                # no joblib.load() ? avoids the expensive disk read every request)
                _p_prefix = "prophet_"
                _p_safe   = tower_id.replace("-", "").replace(" ", "_").upper()
                _p_vlist  = [
                    v for v in _cong_reg.list_versions()
                    if v.startswith(f"{_p_prefix}{_p_safe}")
                ]
                _p_ver_label = _p_vlist[-1] if _p_vlist else f"prophet_{_p_safe}_v1"

                series = get_utilization_series(tower_id, operator_id, hours=24)

                p_result = get_prophet_cache().get_forecast(
                    tower_id=tower_id,
                    series=series,
                    horizon_hours=horizon_hours,
                    operator_id=operator_id,
                    version=_p_ver_label,
                )
                if p_result is not None and p_result.peak_utilization > 0:
                    prophet_peak = float(p_result.peak_utilization)
                    prophet_conf = float(p_result.confidence_score)
                    prophet_ver  = p_result.model_version
            except Exception:
                logger.exception("%s congestion Prophet cache failed tower=%s",
                                 _LOG, tower_id)

            # -- ensemble / single-model / rule fallback --
            final_util, src_tag, ver_tag, conf_float, pred_status = \
                self._blend_congestion(
                    xgb_util,
                    xgb_handle.version if xgb_handle else None,
                    prophet_peak, prophet_conf, prophet_ver,
                    current_util,
                )

            final_util  = max(0.0, min(100.0, final_util))
            cong_prob   = congestion_probability_from_utilization(final_util)
            risk_level  = _prob_to_risk_level(cong_prob, 0.40, 0.60, 0.80)
            conf_pct    = int(round(conf_float * 100))

            # ?? SHAP explainability (XGBoost path only) ?????????????????? #
            top_reasons: list[dict] = []
            explanation: dict = {"method": "unavailable", "confidence": 0.0, "top_reasons": []}
            drivers: list[str] = []

            if (
                xgb_handle is not None
                and xgb_handle.explainer is not None
                and xgb_util is not None
            ):
                try:
                    expl = xgb_handle.explainer.explain_full(
                        feat_vec,
                        xgb_util,
                        risk_level.lower(),
                        top_n=5,
                    )
                    top_reasons = expl.get("top_reasons") or []
                    explanation = {
                        "method":      expl.get("method", "unavailable"),
                        "confidence":  float(expl.get("confidence", 0.0)),
                        "top_reasons": top_reasons,
                    }
                    # Human-readable driver strings for legacy consumers
                    drivers = [
                        f"{r['feature'].replace('_', ' ')}: {r['impact']}% impact"
                        for r in top_reasons
                    ]
                    logger.info(
                        "%s congestion SHAP method=%s top=%s conf=%.3f tower=%s",
                        _LOG, explanation["method"],
                        top_reasons[0]["feature"] if top_reasons else "none",
                        explanation["confidence"], tower_id,
                    )
                except Exception:
                    logger.exception(
                        "%s congestion SHAP call failed -- prediction unaffected tower=%s",
                        _LOG, tower_id,
                    )

            # Fall back to raw explain_prediction() strings when SHAP didn't run
            if not drivers and _xgb_raw_drivers:
                drivers = [
                    f"{d['feature'].replace('_', ' ')}: {d['shap_impact']:+.3f}"
                    for d in _xgb_raw_drivers[:5]
                ]

            logger.info(
                "%s congestion -- tower=%s util=%.1f%% prob=%.3f level=%s src=%s shap=%s (%.3fs)",
                _LOG, tower_id, final_util, cong_prob, risk_level, src_tag,
                explanation["method"], time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=cong_prob,
                risk_level=risk_level,
                source=src_tag,
                confidence_pct=conf_pct,
                model_version=ver_tag,
                status=pred_status,
                drivers=drivers,
                details={
                    "tower_id":              tower_id,
                    "operator_id":           operator_id,
                    "horizon_hours":         horizon_hours,
                    "current_utilization":   round(current_util, 2),
                    "predicted_utilization": round(final_util, 2),
                    "top_reasons":           top_reasons,
                    "explanation":           explanation,
                },
            )
        except Exception as exc:
            return self._error(domain, exc, {"tower_id": tower_id})

    def predict_revenue_leakage(
        self,
        cdr_features: Optional[dict] = None,
        entity_id: Optional[str] = None,
        operator_id: str = "default",
    ) -> dict:
        """
        Predict revenue leakage probability for a CDR or subscriber entity.

        ``cdr_features`` dict keys (see _RevenuLeakageRuleEngine docstring).
        Falls back to the built-in billing-gap rule engine when no ML model
        is loaded.

        Returns standard envelope; ``drivers`` contains human-readable
        leakage descriptions.
        """
        t0 = time.time()
        domain = "revenue_leakage"
        cdr  = cdr_features or {}
        prof = cdr.get("profile") or {}

        # -- attempt ML prediction --
        handle = self._get_ml_model(domain)
        if handle is not None:
            try:
                vec  = self._dict_to_vector(handle, cdr)
                prob = self._proba_from_handle(handle, vec)
                risk_level = _prob_to_risk_level(prob)
                conf = _boundary_confidence(prob)
                logger.info(
                    "%s revenue_leakage ML -- entity=%s prob=%.4f level=%s ver=%s (%.3fs)",
                    _LOG, entity_id, prob, risk_level, handle.version, time.time() - t0,
                )
                return _build_response(
                    domain=domain,
                    probability=prob,
                    risk_level=risk_level,
                    source=handle.source_tag,
                    confidence_pct=conf,
                    model_version=handle.version,
                    status=_Status.OK,
                    details={"entity_id": entity_id, "operator_id": operator_id},
                )
            except Exception as exc:
                logger.exception("%s revenue_leakage ML failed for entity=%s", _LOG, entity_id)
                return self._error(domain, exc, {"entity_id": entity_id})

        # -- billing-gap rule engine fallback --
        try:
            prob, conf, findings = self._revenue_rules.score(cdr, prof)
            risk_level = _prob_to_risk_level(prob)
            logger.info(
                "%s revenue_leakage rules -- entity=%s prob=%.4f level=%s (%.3fs)",
                _LOG, entity_id, prob, risk_level, time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=prob,
                risk_level=risk_level,
                source=_Source.RULE,
                confidence_pct=conf,
                model_version=_RevenuLeakageRuleEngine.VERSION,
                status=_Status.FALLBACK,
                drivers=findings,
                details={"entity_id": entity_id, "operator_id": operator_id},
            )
        except Exception as exc:
            return self._error(domain, exc, {"entity_id": entity_id})

    def predict_customer_experience(
        self,
        cdr_features: Optional[dict] = None,
        entity_id: Optional[str] = None,
        operator_id: str = "default",
        profile: Optional[dict] = None,
        thresholds: Optional[dict] = None,
    ) -> dict:
        """
        Score end-to-end customer experience for a single CDR interaction.

        Preserves all heuristic rules previously inside
        CustomerExperienceAgent, now centralised here so that every
        consumer gets the same probability envelope, validation support,
        and provenance fields.

        No ML model exists for this domain yet ? rule engine is the only
        path; status is always ``_Status.FALLBACK`` until a trained model
        is registered.

        ``cdr_features`` dict keys (all optional):
            call_quality_score, status, duration_seconds,
            billing_amount, call_type, signal_strength

        ``profile`` dict keys (all optional):
            total_records, avg_quality_score, dropped_call_ratio,
            anomaly_count, avg_billing_amount, risk_score_avg

        ``thresholds`` dict keys (override configurable thresholds):
            csat_high, csat_low, repeat_incident, high_value_billing

        Returns standard envelope; ``details`` contains:
            entity_id, operator_id, cx_score, churn_risk, recommendations
        ``drivers`` contains the human-readable experience findings.
        """
        t0     = time.time()
        domain = "customer_experience"
        cdr    = cdr_features or {}

        try:
            prob, conf_pct, cx_score, churn_risk, findings, recommendations = \
                self._cx_rules.score(cdr, profile, thresholds)

            risk_level = _prob_to_risk_level(prob, 0.30, 0.55, 0.75)

            logger.info(
                "%s customer_experience -- entity=%s prob=%.4f level=%s cx=%.1f risk=%s (%.3fs)",
                _LOG, entity_id, prob, risk_level, cx_score, churn_risk, time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=prob,
                risk_level=risk_level,
                source=_Source.RULE,
                confidence_pct=conf_pct,
                model_version=_CustomerExperienceRuleEngine.VERSION,
                status=_Status.FALLBACK,
                drivers=findings,
                details={
                    "entity_id":       entity_id,
                    "operator_id":     operator_id,
                    "cx_score":        cx_score,
                    "churn_risk":      churn_risk,
                    "recommendations": recommendations,
                },
            )
        except Exception as exc:
            return self._error(domain, exc, {"entity_id": entity_id})

    def predict_tower_failure(
        self,
        tower_id: str,
        operator_id: str = "default",
        network_metrics: Optional[dict] = None,
    ) -> dict:
        """
        Predict near-term tower failure probability.

        ``network_metrics`` dict keys (see _TowerFailureRuleEngine docstring).
        When omitted, the service attempts to fetch live metrics from the DB.
        Falls back to the built-in rule engine when no ML model is loaded.

        Returns standard envelope; ``drivers`` contains degradation signals.
        """
        t0 = time.time()
        domain = "tower_failure"
        metrics = network_metrics or {}

        # -- auto-fetch live metrics from DB when not provided --
        if not metrics:
            try:
                metrics = self._fetch_tower_metrics(tower_id, operator_id)
            except Exception:
                logger.warning("%s tower_failure: could not fetch metrics for tower=%s",
                               _LOG, tower_id)

        # -- attempt ML prediction --
        handle = self._get_ml_model(domain)
        if handle is not None:
            try:
                vec  = self._dict_to_vector(handle, metrics)
                prob = self._proba_from_handle(handle, vec)
                risk_level = _prob_to_risk_level(prob)
                conf = _boundary_confidence(prob)
                logger.info(
                    "%s tower_failure ML -- tower=%s prob=%.4f level=%s ver=%s (%.3fs)",
                    _LOG, tower_id, prob, risk_level, handle.version, time.time() - t0,
                )
                return _build_response(
                    domain=domain,
                    probability=prob,
                    risk_level=risk_level,
                    source=handle.source_tag,
                    confidence_pct=conf,
                    model_version=handle.version,
                    status=_Status.OK,
                    details={"tower_id": tower_id, "operator_id": operator_id},
                )
            except Exception as exc:
                logger.exception("%s tower_failure ML failed for tower=%s", _LOG, tower_id)
                return self._error(domain, exc, {"tower_id": tower_id})

        # -- network-metrics rule engine fallback --
        try:
            prob, conf, findings = self._tower_rules.score(metrics)
            risk_level = _prob_to_risk_level(prob)
            logger.info(
                "%s tower_failure rules -- tower=%s prob=%.4f level=%s (%.3fs)",
                _LOG, tower_id, prob, risk_level, time.time() - t0,
            )
            return _build_response(
                domain=domain,
                probability=prob,
                risk_level=risk_level,
                source=_Source.RULE,
                confidence_pct=conf,
                model_version=_TowerFailureRuleEngine.VERSION,
                status=_Status.FALLBACK,
                drivers=findings,
                details={"tower_id": tower_id, "operator_id": operator_id},
            )
        except Exception as exc:
            return self._error(domain, exc, {"tower_id": tower_id})

    # -- ML model cache ------------------------------------------------------

    def _get_ml_model(self, domain: str) -> Optional[_LoadedModel]:
        """Return the cached model handle, loading from disk on first call."""
        with self._cache_lock:
            if domain in self._cache and self._cache[domain] is not None:
                return self._cache[domain]
        handle = self._load_ml_model(domain)
        with self._cache_lock:
            self._cache[domain] = handle
        return handle

    def _load_ml_model(self, domain: str) -> Optional[_LoadedModel]:
        """Per-domain ML model loader. Returns None when no model is available."""
        try:
            if domain == "churn":
                return self._load_churn()
            if domain == "congestion":
                return self._load_congestion()
            return self._load_generic(domain)
        except Exception:
            logger.exception("%s load failed for domain=%s", _LOG, domain)
            return None

    def _load_churn(self) -> Optional[_LoadedModel]:
        from app.ml import churn_model_registry as reg
        model, version = reg.load_latest_model()
        if model is None:
            logger.info("%s churn: no trained model on disk", _LOG)
            return None
        logger.info("%s churn ML model loaded: %s", _LOG, version)

        # Attach SHAP explainer (graceful ? no impact on prediction if it fails)
        explainer = None
        try:
            from app.ml.churn_explainer import ChurnExplainer
            from app.ml.churn_features import FEATURE_NAMES
            booster = model.get_booster()           # BaseChurnModel abstract method
            explainer = ChurnExplainer(booster, FEATURE_NAMES)
            logger.info(
                "%s ChurnExplainer initialised shap_available=%s", _LOG, explainer.available
            )
        except Exception:
            logger.exception("%s ChurnExplainer init failed ? predictions unaffected", _LOG)

        return _LoadedModel(
            model=model, version=version,
            source_tag=_Source.XGBOOST, explainer=explainer,
        )

    def _load_congestion(self) -> Optional[_LoadedModel]:
        from app.ml.congestion import registry as reg
        model, version = reg.load_latest_xgboost_model()
        if model is None:
            logger.info("%s congestion: no trained XGBoost model on disk", _LOG)
            return None
        logger.info("%s congestion ML model loaded: %s", _LOG, version)

        # Attach SHAP explainer ? same pattern as churn, graceful if unavailable
        explainer = None
        try:
            from app.ml.congestion.explainer import CongestionExplainer
            from app.ml.congestion.features import FEATURE_NAMES
            explainer = CongestionExplainer(model, FEATURE_NAMES)
            logger.info(
                "%s CongestionExplainer initialised shap_available=%s",
                _LOG, explainer.available,
            )
        except Exception:
            logger.exception(
                "%s CongestionExplainer init failed -- predictions unaffected", _LOG
            )

        return _LoadedModel(
            model=model, version=version,
            source_tag=_Source.XGBOOST, explainer=explainer,
        )

    def _load_generic(self, domain: str) -> Optional[_LoadedModel]:
        """
        Convention for future ML domains:
            backend/models/{domain}_{algorithm}_v{n}.joblib
        e.g. fraud_xgboost_v1.joblib, revenue_leakage_xgboost_v1.joblib
        Returns None when no file matches.
        """
        import re
        from pathlib import Path

        models_dir = Path(__file__).resolve().parent.parent.parent / "models"
        if not models_dir.exists():
            return None

        candidates: list[tuple[str, int, Path]] = []
        for p in models_dir.glob(f"{domain}_*.joblib"):
            m = re.match(rf"{re.escape(domain)}_(.+)_v(\d+)\.joblib$", p.name)
            if m:
                candidates.append((m.group(1), int(m.group(2)), p))

        if not candidates:
            return None

        algo, num, path = max(candidates, key=lambda c: c[1])
        try:
            import joblib as _jl
            model = _jl.load(path)
        except Exception:
            logger.exception("%s %s: failed to load %s", _LOG, domain, path.name)
            return None

        version = f"{algo}_v{num}"
        src = _Source.XGBOOST if "xgboost" in algo.lower() else algo.capitalize()
        logger.info("%s %s ML model loaded: %s", _LOG, domain, version)
        return _LoadedModel(model=model, version=version, source_tag=src)

    # -- internal helpers ----------------------------------------------------

    @staticmethod
    def _blend_congestion(
        xgb_util:     Optional[float],
        xgb_version:  Optional[str],
        prophet_peak: Optional[float],
        prophet_conf: float,
        prophet_ver:  Optional[str],
        current_util: float,
    ) -> tuple[float, str, str, float, str]:
        """
        Return (utilization, source_tag, version_tag, confidence_float, status).
        Blends XGBoost (60%) + Prophet (40%) when both are available.
        """
        XGB_W, PROP_W = 0.60, 0.40
        if xgb_util is not None and prophet_peak is not None:
            util = XGB_W * xgb_util + PROP_W * prophet_peak
            conf = XGB_W * 0.75 + PROP_W * prophet_conf
            ver  = f"xgb:{xgb_version or 'cached'}|prophet:{prophet_ver or 'v1'}"
            return util, _Source.ENSEMBLE, ver, round(conf, 4), _Status.OK
        if xgb_util is not None:
            return xgb_util, _Source.XGBOOST, xgb_version or "unknown", 0.72, _Status.OK
        if prophet_peak is not None:
            return (prophet_peak, _Source.PROPHET,
                    prophet_ver or "v1", prophet_conf, _Status.OK)
        # deterministic decay rule
        return (current_util * 0.95, _Source.RULE,
                "rule_engine_v1", 0.45, _Status.FALLBACK)

    @staticmethod
    def _dict_to_vector(handle: _LoadedModel, features: dict) -> np.ndarray:
        """Convert a feature dict to an ordered numpy row vector."""
        names = getattr(handle.model, "_feature_names", None) or \
                getattr(handle.model, "feature_names", None)
        if names:
            row = [float(features.get(n, 0.0)) for n in names]
        else:
            row = [float(v) for v in features.values()] if features else [0.0]
        return np.asarray(row, dtype=np.float32).reshape(1, -1)

    @staticmethod
    def _proba_from_handle(handle: _LoadedModel, vec: np.ndarray) -> float:
        """Call predict_proba and return P(positive class)."""
        out = handle.model.predict_proba(vec)
        arr = out[0]
        try:
            return float(arr[-1]) if hasattr(arr, "__len__") else float(arr)
        except (TypeError, IndexError):
            return float(out.flat[-1])

    @staticmethod
    def _fetch_tower_metrics(tower_id: str, operator_id: str) -> dict:
        """Fetch the latest network metrics for a tower from the DB."""
        from app.models.network_metric import NetworkMetric
        row = (
            NetworkMetric.query
            .filter_by(cell_tower_id=tower_id, operator_id=operator_id)
            .order_by(NetworkMetric.timestamp.desc())
            .first()
        )
        if row is None:
            return {}
        return {
            "signal_strength_dbm":       getattr(row, "avg_signal_strength", None),
            "drop_rate":                 getattr(row, "dropped_call_rate", None),
            "packet_loss_pct":           getattr(row, "packet_loss_pct", None),
            "latency_ms":                getattr(row, "avg_latency_ms", None),
            "connection_failures_1h":    getattr(row, "connection_failures", None),
            "utilization_pct":           getattr(row, "utilization_pct", None),
        }

    @staticmethod
    def _error(domain: str, exc: Exception, details: Optional[dict] = None) -> dict:
        logger.exception("%s %s prediction error", _LOG, domain)
        return _build_response(
            domain=domain,
            probability=0.0,
            risk_level=_RiskLevel.LOW,
            source=_Source.NONE,
            confidence_pct=0,
            model_version="N/A",
            status=_Status.ERROR,
            details=details or {},
            error=str(exc),
        )


# ---------------------------------------------------------------------------
# Module-level accessor
# ---------------------------------------------------------------------------

def get_prediction_service() -> PredictionService:
    """Return the process-wide PredictionService singleton."""
    return PredictionService()
