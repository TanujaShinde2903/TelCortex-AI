# -*- coding: utf-8 -*-
import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)

_LOG = "[CHURN_AGENT]"


class ChurnPredictionAgent(BaseAgent):
    agent_type = "churn_prediction"
    description = (
        "Predicts subscriber churn risk by comparing current CDR behaviour "
        "against historical profile baselines"
    )

    # ---- configurable thresholds (still used for CDR-level findings) ----
    QUALITY_DROP_THRESHOLD  = 1.0
    DROP_RATIO_SPIKE        = 0.05
    USAGE_DECLINE_RATIO     = 0.4
    ZERO_BILLING_THRESHOLD  = 0.01
    WEAK_SIGNAL_THRESHOLD   = -90

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.QUALITY_DROP_THRESHOLD = cfg.get("QUALITY_DROP_THRESHOLD", self.QUALITY_DROP_THRESHOLD)
            self.DROP_RATIO_SPIKE       = cfg.get("DROP_RATIO_SPIKE",       self.DROP_RATIO_SPIKE)
            self.USAGE_DECLINE_RATIO    = cfg.get("USAGE_DECLINE_RATIO",    self.USAGE_DECLINE_RATIO)
            self.ZERO_BILLING_THRESHOLD = cfg.get("ZERO_BILLING_THRESHOLD", self.ZERO_BILLING_THRESHOLD)
            self.WEAK_SIGNAL_THRESHOLD  = cfg.get("WEAK_SIGNAL_THRESHOLD",  self.WEAK_SIGNAL_THRESHOLD)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    # ---- LLM path (unchanged) ----

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom churn prediction AI agent. Analyze CDR data combined with "
            "the subscriber's historical profile to identify churn risk indicators: declining "
            "call quality, increased dropped calls, reduced usage, billing disputes, weak signal, "
            "and behavioral shifts. Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "churn_probability (float 0-1), retention_action (string or null -- one of: "
            "offer_discount, priority_support, loyalty_bonus, network_improvement, plan_upgrade, null)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for churn risk:\n"
            f"Caller: {cdr['caller_number']}, Type: {cdr['call_type']}\n"
            f"Duration: {cdr['duration_seconds']}s, Billing: ${cdr['billing_amount']}\n"
            f"Quality: {cdr['call_quality_score']}/5, Signal: {cdr['signal_strength']}dBm\n"
            f"Status: {cdr['status']}, Tower: {cdr['cell_tower_id']}\n"
            f"International: {cdr['is_international']}"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nSubscriber profile ({profile['total_records']} records):\n"
                f"Avg duration: {profile['avg_call_duration']:.0f}s, "
                f"Avg billing: ${profile['avg_billing_amount']:.2f}\n"
                f"Avg quality: {profile['avg_quality_score']:.1f}/5, "
                f"Avg signal: {profile['avg_signal_strength']:.0f}dBm\n"
                f"Drop ratio: {profile['dropped_call_ratio']:.1%}, "
                f"Intl ratio: {profile['international_call_ratio']:.1%}\n"
                f"Historical risk: {profile['risk_score_avg']:.1f}, "
                f"Times flagged: {profile['anomaly_count']}\n"
                f"Total calls: {profile['total_calls']}, "
                f"SMS: {profile['total_sms']}, Data: {profile['total_data_sessions']}"
            )
        return prompt

    # ---- Rule-based path: scoring delegated to PredictionService ----

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()

        caller      = cdr.get("caller_number", "")
        operator_id = cdr.get("operator_id", "default")

        # ------------------------------------------------------------------
        # 1. Get churn score from PredictionService (ML or profile fallback)
        # ------------------------------------------------------------------
        from app.services.prediction_service import get_prediction_service
        prediction = get_prediction_service().predict_churn(caller, operator_id)

        probability   = float(prediction.get("probability", 0.0))
        confidence    = float(prediction.get("confidence", 50)) / 100.0   # 0-1
        source        = prediction.get("source", "Rule Engine")
        model_version = prediction.get("model_version", "N/A")
        pred_status   = prediction.get("status", "ok")
        risk_score    = probability * 100

        if pred_status in ("error", "unavailable"):
            logger.warning(
                "%s predict_churn returned status=%s for caller=%s",
                _LOG, pred_status, caller,
            )

        # ------------------------------------------------------------------
        # 2. CDR-level context: findings / recommendations / retention_action
        #    (threshold checks no longer contribute to scoring)
        # ------------------------------------------------------------------
        findings      = []
        recommendations = []
        retention_action = None

        quality   = cdr.get("call_quality_score", 5.0)
        signal    = cdr.get("signal_strength", -50)
        status    = cdr.get("status", "completed")
        duration  = cdr.get("duration_seconds", 0)
        billing   = cdr.get("billing_amount", 0)
        is_intl   = cdr.get("is_international", False)
        has_profile = profile and profile.get("total_records", 0) >= 3

        if has_profile:
            avg_quality  = profile.get("avg_quality_score", 3.0)
            quality_drop = avg_quality - quality
            if quality_drop > self.QUALITY_DROP_THRESHOLD:
                findings.append(
                    f"Call quality declined {quality_drop:.1f} pts below average "
                    f"({avg_quality:.1f} -> {quality}) -- satisfaction dropping"
                )
                retention_action = "priority_support"

            baseline_drop = profile.get("dropped_call_ratio", 0)
            if status in ("dropped", "failed") and baseline_drop > self.DROP_RATIO_SPIKE:
                findings.append(
                    f"Subscriber has {baseline_drop:.1%} drop rate -- "
                    f"persistent service issues drive churn"
                )
                if not retention_action:
                    retention_action = "network_improvement"
                recommendations.append("Prioritize network quality in subscriber's area")

            avg_duration = profile.get("avg_call_duration", 0) or 1
            if duration < avg_duration * self.USAGE_DECLINE_RATIO and duration > 0:
                findings.append(
                    f"Usage declined: {duration}s vs average {avg_duration:.0f}s "
                    f"({duration / avg_duration:.0%} of normal) -- disengagement signal"
                )
                if not retention_action:
                    retention_action = "offer_discount"

            baseline_intl = profile.get("international_call_ratio", 0)
            if is_intl and baseline_intl < 0.05:
                findings.append(
                    f"New international usage (baseline {baseline_intl:.1%}) -- "
                    f"may be exploring alternatives"
                )
                if not retention_action:
                    retention_action = "plan_upgrade"

            if profile.get("anomaly_count", 0) >= 3:
                findings.append(
                    f"Flagged {profile['anomaly_count']} times -- "
                    f"repeated issues erode loyalty"
                )
                recommendations.append("Proactive outreach before subscriber leaves")
        else:
            if quality < 2.0:
                findings.append(f"Poor quality ({quality}/5) without history -- potential churn risk")
            if status in ("dropped", "failed"):
                findings.append(f"Call {status} -- negative experience")

        if billing < self.ZERO_BILLING_THRESHOLD and status == "completed" and duration > 30:
            findings.append(
                f"Near-zero billing (${billing:.2f}) on completed call -- "
                f"possible billing dispute or plan issue"
            )
            if not retention_action:
                retention_action = "offer_discount"
            recommendations.append("Review billing accuracy and contact subscriber")

        if signal < self.WEAK_SIGNAL_THRESHOLD:
            findings.append(f"Weak signal ({signal}dBm) -- poor coverage drives churn")
            if not retention_action:
                retention_action = "network_improvement"

        # ------------------------------------------------------------------
        # 3. Merge ML-model drivers into findings (XGBoost / Prophet only)
        # ------------------------------------------------------------------
        if source not in ("Rule Engine", "Unavailable"):
            for driver in prediction.get("drivers", []):
                findings.append(f"[{source}] {driver}")

        # Adopt retention_action from prediction_service when CDR has no opinion
        if not retention_action:
            retention_action = prediction.get("details", {}).get("retention_action")

        if not findings:
            findings.append("No significant churn indicators detected in this CDR")
        if not recommendations:
            if risk_score >= 40:
                recommendations.append("Schedule proactive retention call")
            else:
                recommendations.append("Monitor subscriber activity")

        return {
            "risk_score":        self._clamp_score(risk_score),
            "confidence":        round(min(0.95, confidence), 4),
            "findings":          findings,
            "recommendations":   recommendations,
            "churn_probability": round(probability, 4),
            "retention_action":  retention_action,
            "prediction_source": source,
            "model_version":     model_version,
        }
