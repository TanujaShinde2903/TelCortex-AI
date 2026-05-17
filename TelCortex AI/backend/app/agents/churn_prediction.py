import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)


class ChurnPredictionAgent(BaseAgent):
    agent_type = "churn_prediction"
    description = "Predicts subscriber churn risk by comparing current CDR behavior against historical profile baselines"

    QUALITY_DROP_THRESHOLD = 1.0
    DROP_RATIO_SPIKE = 0.05
    USAGE_DECLINE_RATIO = 0.4
    ZERO_BILLING_THRESHOLD = 0.01
    WEAK_SIGNAL_THRESHOLD = -90

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.QUALITY_DROP_THRESHOLD = cfg.get("QUALITY_DROP_THRESHOLD", self.QUALITY_DROP_THRESHOLD)
            self.DROP_RATIO_SPIKE = cfg.get("DROP_RATIO_SPIKE", self.DROP_RATIO_SPIKE)
            self.USAGE_DECLINE_RATIO = cfg.get("USAGE_DECLINE_RATIO", self.USAGE_DECLINE_RATIO)
            self.ZERO_BILLING_THRESHOLD = cfg.get("ZERO_BILLING_THRESHOLD", self.ZERO_BILLING_THRESHOLD)
            self.WEAK_SIGNAL_THRESHOLD = cfg.get("WEAK_SIGNAL_THRESHOLD", self.WEAK_SIGNAL_THRESHOLD)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom churn prediction AI agent. Analyze CDR data combined with "
            "the subscriber's historical profile to identify churn risk indicators: declining "
            "call quality, increased dropped calls, reduced usage, billing disputes, weak signal, "
            "and behavioral shifts. Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "churn_probability (float 0-1), retention_action (string or null — one of: "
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
                f"Avg duration: {profile['avg_call_duration']:.0f}s, Avg billing: ${profile['avg_billing_amount']:.2f}\n"
                f"Avg quality: {profile['avg_quality_score']:.1f}/5, Avg signal: {profile['avg_signal_strength']:.0f}dBm\n"
                f"Drop ratio: {profile['dropped_call_ratio']:.1%}, Intl ratio: {profile['international_call_ratio']:.1%}\n"
                f"Historical risk: {profile['risk_score_avg']:.1f}, Times flagged: {profile['anomaly_count']}\n"
                f"Total calls: {profile['total_calls']}, SMS: {profile['total_sms']}, Data: {profile['total_data_sessions']}"
            )
        return prompt

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()
        risk_score = 0.0
        findings = []
        recommendations = []
        retention_action = None

        quality = cdr.get("call_quality_score", 5.0)
        signal = cdr.get("signal_strength", -50)
        status = cdr.get("status", "completed")
        duration = cdr.get("duration_seconds", 0)
        billing = cdr.get("billing_amount", 0)
        is_intl = cdr.get("is_international", False)

        has_profile = profile and profile.get("total_records", 0) >= 3

        # --- Profile-dependent signals (strongest churn indicators) ---
        if has_profile:
            avg_quality = profile.get("avg_quality_score", 3.0)
            quality_drop = avg_quality - quality
            if quality_drop > self.QUALITY_DROP_THRESHOLD:
                risk_score += 20
                findings.append(
                    f"Call quality declined {quality_drop:.1f} pts below average "
                    f"({avg_quality:.1f} → {quality}) — satisfaction dropping"
                )
                retention_action = "priority_support"

            baseline_drop = profile.get("dropped_call_ratio", 0)
            if status in ("dropped", "failed") and baseline_drop > self.DROP_RATIO_SPIKE:
                risk_score += 25
                findings.append(
                    f"Subscriber has {baseline_drop:.1%} drop rate — "
                    f"persistent service issues drive churn"
                )
                if not retention_action:
                    retention_action = "network_improvement"
                recommendations.append("Prioritize network quality in subscriber's area")

            avg_duration = profile.get("avg_call_duration", 0) or 1
            if duration < avg_duration * self.USAGE_DECLINE_RATIO and duration > 0:
                risk_score += 15
                findings.append(
                    f"Usage declined: {duration}s vs average {avg_duration:.0f}s "
                    f"({duration / avg_duration:.0%} of normal) — disengagement signal"
                )
                if not retention_action:
                    retention_action = "offer_discount"

            baseline_intl = profile.get("international_call_ratio", 0)
            if is_intl and baseline_intl < 0.05:
                risk_score += 10
                findings.append(
                    f"New international usage (baseline {baseline_intl:.1%}) — "
                    f"may be exploring alternatives"
                )
                if not retention_action:
                    retention_action = "plan_upgrade"

            if profile.get("anomaly_count", 0) >= 3:
                risk_score += 10
                findings.append(
                    f"Flagged {profile['anomaly_count']} times — "
                    f"repeated issues erode loyalty"
                )
                recommendations.append("Proactive outreach before subscriber leaves")
        else:
            if quality < 2.0:
                risk_score += 15
                findings.append(f"Poor quality ({quality}/5) without history — potential churn risk")
            if status in ("dropped", "failed"):
                risk_score += 15
                findings.append(f"Call {status} — negative experience")

        # --- Profile-independent signals ---
        if billing < self.ZERO_BILLING_THRESHOLD and status == "completed" and duration > 30:
            risk_score += 20
            findings.append(
                f"Near-zero billing (${billing:.2f}) on completed call — "
                f"possible billing dispute or plan issue"
            )
            if not retention_action:
                retention_action = "offer_discount"
            recommendations.append("Review billing accuracy and contact subscriber")

        if signal < self.WEAK_SIGNAL_THRESHOLD:
            risk_score += 10
            findings.append(
                f"Weak signal ({signal}dBm) — poor coverage drives churn"
            )
            if not retention_action:
                retention_action = "network_improvement"

        if not findings:
            findings.append("No significant churn indicators detected")
            recommendations.append("Continue standard engagement")

        if not recommendations:
            if risk_score >= 40:
                recommendations.append("Schedule proactive retention call")
            else:
                recommendations.append("Monitor subscriber activity")

        churn_probability = round(min(1.0, risk_score / 100), 2)

        return {
            "risk_score": self._clamp_score(risk_score),
            "confidence": round(min(0.95, 0.5 + risk_score / 150), 2),
            "findings": findings,
            "recommendations": recommendations,
            "churn_probability": churn_probability,
            "retention_action": retention_action,
        }
