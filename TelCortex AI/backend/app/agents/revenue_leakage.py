import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)


class RevenueLeakageAgent(BaseAgent):
    agent_type = "revenue_leakage"
    description = "Identifies billing discrepancies, zero-rated misuse, interconnect leakage, and revenue assurance issues"

    VOICE_RATE_PER_SEC = 0.015
    DATA_RATE_PER_MB = 0.008
    SMS_RATE = 0.10
    INTL_MULTIPLIER = 3.5
    ZERO_BILLING_THRESHOLD = 0.01
    UNDERBILLING_RATIO = 0.5

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.VOICE_RATE_PER_SEC = cfg.get("VOICE_RATE_PER_SEC", self.VOICE_RATE_PER_SEC)
            self.DATA_RATE_PER_MB = cfg.get("DATA_RATE_PER_MB", self.DATA_RATE_PER_MB)
            self.SMS_RATE = cfg.get("SMS_RATE", self.SMS_RATE)
            self.INTL_MULTIPLIER = cfg.get("INTL_MULTIPLIER", self.INTL_MULTIPLIER)
            self.ZERO_BILLING_THRESHOLD = cfg.get("ZERO_BILLING_THRESHOLD", self.ZERO_BILLING_THRESHOLD)
            self.UNDERBILLING_RATIO = cfg.get("UNDERBILLING_RATIO", self.UNDERBILLING_RATIO)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom revenue assurance AI agent. Analyze CDR data for billing "
            "discrepancies, zero-rated call misuse, interconnect revenue leakage, and "
            "tariff anomalies. If subscriber spending history is provided, compare current "
            "billing against their typical pattern. "
            "Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "leakage_type (string or null), estimated_loss (float)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for revenue leakage:\n"
            f"Type: {cdr['call_type']}, Duration: {cdr['duration_seconds']}s\n"
            f"Billing: ${cdr['billing_amount']}, International: {cdr['is_international']}\n"
            f"Data Usage: {cdr['data_usage_mb']}MB, Status: {cdr['status']}\n"
            f"Caller: {cdr['caller_number']}, Callee: {cdr['callee_number']}"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nSubscriber spending baseline:\n"
                f"Avg billing: ${profile['avg_billing_amount']:.2f}, Avg duration: {profile['avg_call_duration']:.0f}s\n"
                f"Intl ratio: {profile['international_call_ratio']:.1%}"
            )
        return prompt

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()
        risk_score = 0.0
        findings = []
        recommendations = []
        leakage_type = None
        estimated_loss = 0.0

        call_type = cdr.get("call_type", "voice")
        duration = cdr.get("duration_seconds", 0)
        billing = cdr.get("billing_amount", 0)
        is_intl = cdr.get("is_international", False)
        data_usage = cdr.get("data_usage_mb", 0)
        status = cdr.get("status", "completed")

        if status != "completed":
            if billing > 0 and duration < 5:
                risk_score += 10
                findings.append(f"Charged ${billing:.2f} for {status} call of {duration}s")
                recommendations.append("Review billing rules for incomplete calls")

        multiplier = self.INTL_MULTIPLIER if is_intl else 1.0

        if call_type == "voice" and duration > 0:
            expected = duration * self.VOICE_RATE_PER_SEC * multiplier
            if billing < expected * self.UNDERBILLING_RATIO and billing < expected - 1.0:
                loss = expected - billing
                risk_score += 35
                estimated_loss = round(loss, 2)
                findings.append(
                    f"Voice underbilling: charged ${billing:.2f}, expected ~${expected:.2f} "
                    f"(loss: ${loss:.2f})"
                )
                leakage_type = "voice_underbilling"
                recommendations.append("Audit rating engine for this tariff plan")

        elif call_type == "data" and data_usage > 0:
            expected = data_usage * self.DATA_RATE_PER_MB * multiplier
            if billing < expected * self.UNDERBILLING_RATIO and billing < expected - 0.5:
                loss = expected - billing
                risk_score += 30
                estimated_loss = round(loss, 2)
                findings.append(
                    f"Data underbilling: charged ${billing:.2f} for {data_usage:.1f}MB, "
                    f"expected ~${expected:.2f}"
                )
                leakage_type = "data_underbilling"
                recommendations.append("Check data rating rules and zero-rating policies")

        elif call_type == "sms":
            expected = self.SMS_RATE * multiplier
            if billing < expected * 0.3:
                loss = expected - billing
                risk_score += 15
                estimated_loss = round(loss, 2)
                findings.append(f"SMS billed at ${billing:.2f}, expected ${expected:.2f}")
                leakage_type = "sms_underbilling"

        if is_intl and billing < self.ZERO_BILLING_THRESHOLD and duration > 30:
            risk_score += 40
            expected_min = duration * self.VOICE_RATE_PER_SEC * self.INTL_MULTIPLIER
            estimated_loss = round(max(estimated_loss, expected_min), 2)
            findings.append(
                f"International {'call' if call_type == 'voice' else 'session'} "
                f"with near-zero billing (${billing:.2f})"
            )
            leakage_type = "zero_rated_intl"
            recommendations.append("Investigate possible interconnect bypass or zero-rating abuse")

        if billing < self.ZERO_BILLING_THRESHOLD and duration > 60 and status == "completed":
            risk_score += 20
            findings.append("Completed call/session with zero billing — possible CDR mediation gap")
            if not leakage_type:
                leakage_type = "mediation_gap"
            recommendations.append("Check CDR mediation pipeline for missing records")

        # --- Profile-based billing analysis ---
        if profile and profile.get("total_records", 0) >= 3:
            avg_bill = profile.get("avg_billing_amount", 0)
            if avg_bill > 0 and billing > 0:
                ratio = billing / avg_bill
                if ratio > 5 and billing > 5:
                    risk_score += 15
                    findings.append(
                        f"Billing ${billing:.2f} is {ratio:.1f}x subscriber's average (${avg_bill:.2f}) — "
                        f"possible tariff misconfiguration"
                    )
                    if not leakage_type:
                        leakage_type = "billing_spike"
                    recommendations.append("Verify tariff plan assignment for this subscriber")
                elif ratio < 0.1 and avg_bill > 1 and duration > 60:
                    risk_score += 10
                    findings.append(
                        f"Billing ${billing:.2f} is {ratio:.0%} of subscriber's average (${avg_bill:.2f}) — "
                        f"possible rating failure"
                    )
                    if not leakage_type:
                        leakage_type = "billing_anomaly"

        if not findings:
            findings.append("Billing appears consistent with usage parameters")
            recommendations.append("No revenue discrepancy detected")

        return {
            "risk_score": self._clamp_score(risk_score),
            "confidence": round(min(0.95, 0.6 + risk_score / 180), 2),
            "findings": findings,
            "recommendations": recommendations,
            "leakage_type": leakage_type,
            "estimated_loss": estimated_loss,
        }
