# -*- coding: utf-8 -*-
import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)

_LOG = "[FRAUD_AGENT]"


class FraudDetectionAgent(BaseAgent):
    agent_type = "fraud_detection"
    description = (
        "Analyzes CDR patterns for fraudulent activity including SIM box fraud, "
        "premium rate abuse, and rapid sequential calls"
    )

    # ---- configurable thresholds (still used for fraud-type classification) ----
    PREMIUM_PREFIXES              = ["+900", "+976", "+809", "+284", "+649"]
    DURATION_ANOMALY_THRESHOLD    = 7200
    LOW_BILLING_RATIO_THRESHOLD   = 0.005
    RAPID_CALL_DURATION_THRESHOLD = 15
    WEAK_SIGNAL_THRESHOLD         = -95

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.PREMIUM_PREFIXES              = cfg.get("PREMIUM_PREFIXES",              self.PREMIUM_PREFIXES)
            self.DURATION_ANOMALY_THRESHOLD    = cfg.get("DURATION_ANOMALY_THRESHOLD",    self.DURATION_ANOMALY_THRESHOLD)
            self.LOW_BILLING_RATIO_THRESHOLD   = cfg.get("LOW_BILLING_RATIO_THRESHOLD",   self.LOW_BILLING_RATIO_THRESHOLD)
            self.RAPID_CALL_DURATION_THRESHOLD = cfg.get("RAPID_CALL_DURATION_THRESHOLD", self.RAPID_CALL_DURATION_THRESHOLD)
            self.WEAK_SIGNAL_THRESHOLD         = cfg.get("WEAK_SIGNAL_THRESHOLD",         self.WEAK_SIGNAL_THRESHOLD)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    # ---- LLM path (unchanged) ----

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom fraud detection AI agent. Analyze CDR (Call Detail Records) "
            "for fraudulent patterns including: SIM box fraud, premium rate number abuse, "
            "rapid sequential dialing, abnormal call durations, and billing anomalies. "
            "If subscriber profile history is provided, compare current behavior against "
            "their baseline to detect sudden changes. "
            "Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "fraud_type (string or null)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for fraud:\n"
            f"Caller: {cdr['caller_number']}, Callee: {cdr['callee_number']}\n"
            f"Type: {cdr['call_type']}, Duration: {cdr['duration_seconds']}s\n"
            f"International: {cdr['is_international']}, Billing: ${cdr['billing_amount']}\n"
            f"Signal: {cdr['signal_strength']}dBm, Tower: {cdr['cell_tower_id']}\n"
            f"Status: {cdr['status']}, Quality: {cdr['call_quality_score']}\n"
            f"IMSI: {cdr.get('imsi', 'N/A')}, IMEI: {cdr.get('imei', 'N/A')}"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nSubscriber baseline ({profile['total_records']} records):\n"
                f"Avg duration: {profile['avg_call_duration']:.0f}s, "
                f"Avg billing: ${profile['avg_billing_amount']:.2f}\n"
                f"Intl ratio: {profile['international_call_ratio']:.1%}, "
                f"Usual towers: {', '.join(profile.get('frequent_towers', [])[:3])}\n"
                f"Historical risk: {profile['risk_score_avg']:.1f}, "
                f"Times flagged: {profile['anomaly_count']}"
            )
        return prompt

    # ---- Rule-based path: scoring delegated to PredictionService ----

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()

        caller      = cdr.get("caller_number", "")
        operator_id = cdr.get("operator_id", "default")

        # ------------------------------------------------------------------
        # 1. Get fraud score from PredictionService (ML or rule engine)
        # ------------------------------------------------------------------
        from app.services.prediction_service import get_prediction_service
        cdr_features = {
            "callee_number":  cdr.get("callee_number", ""),
            "duration":       float(cdr.get("duration_seconds", 0) or 0),
            "billing_amount": float(cdr.get("billing_amount", 0) or 0),
            "signal_strength": float(cdr.get("signal_strength", -70) or -70),
            "is_international": bool(cdr.get("is_international", False)),
            "call_type":      cdr.get("call_type", "voice"),
            "cell_tower_id":  cdr.get("cell_tower_id", ""),
            "profile":        profile or {},
        }
        prediction = get_prediction_service().predict_fraud(cdr_features, caller, operator_id)

        probability   = float(prediction.get("probability", 0.0))
        confidence    = float(prediction.get("confidence", 50)) / 100.0
        source        = prediction.get("source", "Rule Engine")
        model_version = prediction.get("model_version", "N/A")
        pred_status   = prediction.get("status", "ok")
        risk_score    = probability * 100

        if pred_status in ("error", "unavailable"):
            logger.warning(
                "%s predict_fraud returned status=%s for caller=%s",
                _LOG, pred_status, caller,
            )

        # ------------------------------------------------------------------
        # 2. CDR-level context: fraud-type classification, findings,
        #    recommendations, and estimated_loss.
        #    Threshold checks classify the CDR -- they do NOT compute the score.
        # ------------------------------------------------------------------
        findings      = []
        recommendations = []
        fraud_type    = None

        callee    = cdr.get("callee_number", "") or ""
        duration  = float(cdr.get("duration_seconds", 0) or 0)
        billing   = float(cdr.get("billing_amount", 0) or 0)
        signal    = float(cdr.get("signal_strength", -70) or -70)
        is_intl   = bool(cdr.get("is_international", False))
        call_type = cdr.get("call_type", "voice")

        # Premium-rate destination
        for prefix in self.PREMIUM_PREFIXES:
            if callee.startswith(prefix):
                findings.append(f"Call to premium rate number ({prefix}x)")
                fraud_type = "premium_rate_abuse"
                recommendations.append("Block premium rate numbers and investigate subscriber")
                break

        # Abnormal per-second billing rate
        if duration > 0 and billing > 0:
            rate_per_sec = billing / duration
            if rate_per_sec > 0.10:
                findings.append(f"Abnormally high per-second rate: ${rate_per_sec:.4f}/s")
                recommendations.append("Review tariff plan for this subscriber")

        # Rapid short voice call (robocall pattern)
        if duration < self.RAPID_CALL_DURATION_THRESHOLD and call_type == "voice":
            findings.append(
                f"Very short call duration ({duration:.0f}s) -- "
                f"possible robocall or rapid sequential pattern"
            )
            if not fraud_type:
                fraud_type = "rapid_sequential"

        # Abnormally long call
        if duration > self.DURATION_ANOMALY_THRESHOLD:
            findings.append(
                f"Abnormally long call: "
                f"{int(duration) // 3600}h {(int(duration) % 3600) // 60}m"
            )
            if not fraud_type:
                fraud_type = "abnormal_duration"
            recommendations.append("Flag for manual review -- possible line hijacking")

        # SIM-box indicator: weak signal + international
        if signal < self.WEAK_SIGNAL_THRESHOLD and is_intl:
            findings.append(
                f"International call with very weak signal ({signal:.0f}dBm) "
                f"-- SIM box indicator"
            )
            if not fraud_type:
                fraud_type = "sim_box"
            recommendations.append("Cross-reference with known SIM box tower locations")

        # International bypass: near-zero billing
        if is_intl and duration > 0 and billing < duration * self.LOW_BILLING_RATIO_THRESHOLD:
            findings.append("International call billed below cost -- possible bypass fraud")
            if not fraud_type:
                fraud_type = "bypass_fraud"
            recommendations.append("Audit interconnect billing for this route")

        # Profile-based deviations
        if profile and profile.get("total_records", 0) >= 3:
            baseline_intl = profile.get("international_call_ratio", 0)
            if is_intl and baseline_intl < 0.05:
                findings.append(
                    f"Sudden international call -- subscriber's baseline is "
                    f"{baseline_intl:.1%} international"
                )
                if not fraud_type:
                    fraud_type = "behavioral_deviation"
                recommendations.append(
                    "Verify subscriber identity -- unusual international activity"
                )

            freq_towers = profile.get("frequent_towers", [])
            cur_tower   = cdr.get("cell_tower_id", "")
            avg_dur     = profile.get("avg_call_duration", 0) or 1
            if cur_tower and freq_towers and cur_tower not in freq_towers:
                if duration > avg_dur * 4:
                    findings.append(
                        f"Unusually long call ({duration:.0f}s vs avg {avg_dur:.0f}s) "
                        f"from unfamiliar tower {cur_tower}"
                    )
                    if not fraud_type:
                        fraud_type = "behavioral_deviation"

            if profile.get("anomaly_count", 0) >= 5:
                findings.append(
                    f"Repeat offender -- flagged {profile['anomaly_count']} times previously"
                )
                recommendations.append("Escalate to fraud investigation team")

        # ------------------------------------------------------------------
        # 3. Merge ML-model drivers into findings (XGBoost only, avoid
        #    duplicating rule engine output that overlaps with CDR analysis)
        # ------------------------------------------------------------------
        if source not in ("Rule Engine", "Unavailable"):
            for driver in prediction.get("drivers", []):
                findings.append(f"[{source}] {driver}")

        if not findings:
            findings.append("No fraudulent patterns detected in this CDR")
            recommendations.append("Continue standard monitoring")

        # ------------------------------------------------------------------
        # 4. Estimated financial loss (uses prediction-derived risk_score)
        # ------------------------------------------------------------------
        fraud_multipliers = {
            "premium_rate_abuse":  8.0,
            "sim_box":             5.0,
            "bypass_fraud":        4.0,
            "abnormal_duration":   3.0,
            "rapid_sequential":    2.5,
            "behavioral_deviation": 2.0,
        }
        type_mult      = fraud_multipliers.get(fraud_type or "", 2.0)
        base           = max(billing, 100.0)
        estimated_loss = round(base * type_mult * max(1.0, risk_score / 50.0), 2) \
                         if risk_score > 0 else 0.0

        return {
            "risk_score":        self._clamp_score(risk_score),
            "confidence":        round(min(0.95, confidence), 4),
            "findings":          findings,
            "recommendations":   recommendations,
            "fraud_type":        fraud_type,
            "estimated_loss":    estimated_loss,
            "prediction_source": source,
            "model_version":     model_version,
        }
