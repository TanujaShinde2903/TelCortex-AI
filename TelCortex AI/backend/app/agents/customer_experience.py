# -*- coding: utf-8 -*-
import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)

_LOG = "[CX_AGENT]"


class CustomerExperienceAgent(BaseAgent):
    agent_type = "customer_experience"
    description = (
        "Analyzes end-to-end customer experience: satisfaction scores, service continuity, "
        "repeated degradation events, and churn-risk signals derived from CDR quality patterns"
    )

    # Configurable thresholds — loaded from agent_config_service at runtime
    # and forwarded to prediction_service as the ``thresholds`` dict so the
    # centralised rule engine applies the same operator-specific values.
    CSAT_HIGH_THRESHOLD      = 4.0
    CSAT_LOW_THRESHOLD       = 2.5
    CHURN_RISK_HISTORY_COUNT = 3
    REPEAT_INCIDENT_THRESHOLD = 4
    HIGH_VALUE_BILLING_THRESHOLD = 5.0

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.CSAT_HIGH_THRESHOLD       = cfg.get("CSAT_HIGH_THRESHOLD",       self.CSAT_HIGH_THRESHOLD)
            self.CSAT_LOW_THRESHOLD        = cfg.get("CSAT_LOW_THRESHOLD",        self.CSAT_LOW_THRESHOLD)
            self.CHURN_RISK_HISTORY_COUNT  = cfg.get("CHURN_RISK_HISTORY_COUNT",  self.CHURN_RISK_HISTORY_COUNT)
            self.REPEAT_INCIDENT_THRESHOLD = cfg.get("REPEAT_INCIDENT_THRESHOLD", self.REPEAT_INCIDENT_THRESHOLD)
            self.HIGH_VALUE_BILLING_THRESHOLD = cfg.get(
                "HIGH_VALUE_BILLING_THRESHOLD", self.HIGH_VALUE_BILLING_THRESHOLD
            )
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    # ---- LLM path (unchanged) -----------------------------------------------

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom customer experience AI agent. Analyze CDR records to assess "
            "end-to-end customer satisfaction, detect service degradation, identify at-risk "
            "high-value subscribers, and flag patterns that indicate imminent churn. "
            "Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "cx_score (0-100, higher is better), churn_risk (low/medium/high)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for customer experience:\n"
            f"Caller: {cdr['caller_number']}, Quality: {cdr['call_quality_score']}/5.0\n"
            f"Status: {cdr['status']}, Duration: {cdr['duration_seconds']}s\n"
            f"Signal: {cdr['signal_strength']}dBm, Type: {cdr['call_type']}\n"
            f"Billing: ${cdr['billing_amount']}, International: {cdr['is_international']}"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nCustomer history ({profile['total_records']} sessions):\n"
                f"Avg quality: {profile['avg_quality_score']:.1f}/5, "
                f"Drop rate: {profile['dropped_call_ratio']:.1%}\n"
                f"Avg billing: ${profile['avg_billing_amount']:.2f}, "
                f"Flagged count: {profile['anomaly_count']}\n"
                f"Risk avg: {profile['risk_score_avg']:.1f}"
            )
        return prompt

    # ---- Rule-based path: scoring delegated to PredictionService -----------

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()

        caller      = cdr.get("caller_number", "")
        operator_id = cdr.get("operator_id", "default")

        # ------------------------------------------------------------------
        # 1. Forward configurable thresholds to prediction_service so the
        #    centralised rule engine uses the same operator-specific values.
        # ------------------------------------------------------------------
        thresholds = {
            "csat_high":          self.CSAT_HIGH_THRESHOLD,
            "csat_low":           self.CSAT_LOW_THRESHOLD,
            "churn_risk_history": self.CHURN_RISK_HISTORY_COUNT,
            "repeat_incident":    self.REPEAT_INCIDENT_THRESHOLD,
            "high_value_billing": self.HIGH_VALUE_BILLING_THRESHOLD,
        }

        # ------------------------------------------------------------------
        # 2. Delegate all scoring to PredictionService
        # ------------------------------------------------------------------
        from app.services.prediction_service import get_prediction_service
        prediction = get_prediction_service().predict_customer_experience(
            cdr_features=cdr,
            entity_id=caller,
            operator_id=operator_id,
            profile=profile,
            thresholds=thresholds,
        )

        probability   = float(prediction.get("probability", 0.0))
        confidence    = float(prediction.get("confidence", 60)) / 100.0
        source        = prediction.get("source", "Rule Engine")
        model_version = prediction.get("model_version", "N/A")
        pred_status   = prediction.get("status", "ok")
        risk_score    = probability * 100

        if pred_status in ("error", "unavailable"):
            logger.warning(
                "%s predict_customer_experience returned status=%s for caller=%s",
                _LOG, pred_status, caller,
            )

        # ------------------------------------------------------------------
        # 3. Extract CX-specific details from the prediction envelope
        # ------------------------------------------------------------------
        details          = prediction.get("details") or {}
        cx_score         = float(details.get("cx_score", round(min(100.0, 3.0 * 20), 1)))
        churn_risk       = str(details.get("churn_risk", "low"))
        recommendations  = list(details.get("recommendations") or [])

        # Findings = the rule engine's human-readable drivers
        findings = list(prediction.get("drivers") or [])

        # ------------------------------------------------------------------
        # 4. Sensible fallbacks when prediction is unavailable
        # ------------------------------------------------------------------
        if not findings:
            findings.append(
                "Customer experience within acceptable parameters - no action required"
            )
        if not recommendations:
            if risk_score >= 40:
                recommendations.append("Schedule proactive retention outreach")
            else:
                recommendations.append("Continue standard service monitoring")

        return {
            "risk_score":        self._clamp_score(risk_score),
            "confidence":        round(min(0.95, confidence), 4),
            "findings":          findings,
            "recommendations":   recommendations,
            "cx_score":          cx_score,
            "churn_risk":        churn_risk,
            "prediction_source": source,
            "model_version":     model_version,
        }