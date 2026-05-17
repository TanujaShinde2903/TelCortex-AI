import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)


class QoSMonitorAgent(BaseAgent):
    agent_type = "qos_monitor"
    description = "Monitors Quality of Service metrics including call quality, latency, jitter, and SLA compliance"

    QUALITY_EXCELLENT = 4.0
    QUALITY_GOOD = 3.0
    QUALITY_FAIR = 2.0
    SIGNAL_GOOD = -70
    SIGNAL_FAIR = -85
    SLA_QUALITY_TARGET = 3.5
    SLA_DROP_RATE_MAX = 0.05

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.QUALITY_EXCELLENT = cfg.get("QUALITY_EXCELLENT", self.QUALITY_EXCELLENT)
            self.QUALITY_GOOD = cfg.get("QUALITY_GOOD", self.QUALITY_GOOD)
            self.QUALITY_FAIR = cfg.get("QUALITY_FAIR", self.QUALITY_FAIR)
            self.SIGNAL_GOOD = cfg.get("SIGNAL_GOOD", self.SIGNAL_GOOD)
            self.SIGNAL_FAIR = cfg.get("SIGNAL_FAIR", self.SIGNAL_FAIR)
            self.SLA_QUALITY_TARGET = cfg.get("SLA_QUALITY_TARGET", self.SLA_QUALITY_TARGET)
            self.SLA_DROP_RATE_MAX = cfg.get("SLA_DROP_RATE_MAX", self.SLA_DROP_RATE_MAX)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom QoS monitoring AI agent. Analyze CDR data for service "
            "quality issues: MOS score degradation, latency spikes, jitter, packet loss, "
            "and SLA compliance. If subscriber history is provided, detect quality "
            "degradation trends. "
            "Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "qos_grade (A/B/C/D/F), sla_compliant (boolean)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for QoS:\n"
            f"Quality Score: {cdr['call_quality_score']}/5.0\n"
            f"Signal: {cdr['signal_strength']}dBm, Tower: {cdr['cell_tower_id']}\n"
            f"Duration: {cdr['duration_seconds']}s, Status: {cdr['status']}\n"
            f"Type: {cdr['call_type']}, Data: {cdr['data_usage_mb']}MB"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nSubscriber QoS history:\n"
                f"Avg quality: {profile['avg_quality_score']:.1f}/5, Avg signal: {profile['avg_signal_strength']:.0f}dBm\n"
                f"Drop ratio: {profile['dropped_call_ratio']:.1%}"
            )
        return prompt

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()
        risk_score = 0.0
        findings = []
        recommendations = []

        quality = cdr.get("call_quality_score", 5.0)
        signal = cdr.get("signal_strength", -50)
        status = cdr.get("status", "completed")
        duration = cdr.get("duration_seconds", 0)
        call_type = cdr.get("call_type", "voice")
        tower = cdr.get("cell_tower_id", "")
        data_usage = cdr.get("data_usage_mb", 0)

        if quality >= self.QUALITY_EXCELLENT:
            qos_grade = "A"
            findings.append(f"Excellent call quality ({quality}/5.0)")
        elif quality >= self.QUALITY_GOOD:
            qos_grade = "B"
            risk_score += 10
            findings.append(f"Good call quality ({quality}/5.0)")
        elif quality >= self.QUALITY_FAIR:
            qos_grade = "C"
            risk_score += 25
            findings.append(f"Fair call quality ({quality}/5.0) — below target")
            recommendations.append("Investigate potential codec or capacity issues")
        elif quality >= 1.0:
            qos_grade = "D"
            risk_score += 40
            findings.append(f"Poor call quality ({quality}/5.0) — SLA breach risk")
            recommendations.append(f"Prioritize quality improvement on tower {tower}")
        else:
            qos_grade = "F"
            risk_score += 50
            findings.append(f"Critical call quality ({quality}/5.0)")
            recommendations.append("Immediate investigation required — service severely degraded")

        sla_compliant = quality >= self.SLA_QUALITY_TARGET and status == "completed"

        if signal < self.SIGNAL_FAIR:
            risk_score += 15
            findings.append(f"Weak signal ({signal}dBm) degrading quality on tower {tower}")
            recommendations.append("Evaluate coverage enhancement options")
        elif signal < self.SIGNAL_GOOD:
            risk_score += 5
            findings.append(f"Moderate signal strength ({signal}dBm)")

        if status == "dropped":
            risk_score += 20
            sla_compliant = False
            findings.append(f"Call dropped at {duration}s — SLA violation")
            recommendations.append("Review handoff parameters between towers")
        elif status == "failed":
            risk_score += 25
            sla_compliant = False
            findings.append("Call setup failure — SLA violation")
            recommendations.append("Check tower availability and capacity")

        if call_type == "data" and data_usage > 0 and duration > 0:
            throughput = (data_usage * 8) / duration
            if throughput < 1.0:
                risk_score += 15
                findings.append(f"Low data throughput: {throughput:.2f} Mbps")
                recommendations.append("Investigate network congestion or throttling")
            elif throughput < 5.0:
                risk_score += 5
                findings.append(f"Moderate data throughput: {throughput:.2f} Mbps")

        if call_type == "voice" and quality < self.QUALITY_FAIR and signal < self.SIGNAL_FAIR:
            risk_score += 10
            findings.append("Correlated signal and quality degradation — infrastructure issue likely")
            recommendations.append(f"Schedule maintenance inspection for tower {tower}")

        # --- Profile-based QoS analysis ---
        if profile and profile.get("total_records", 0) >= 3:
            avg_q = profile.get("avg_quality_score", 3.0)
            quality_delta = avg_q - quality
            if quality_delta > 1.5:
                risk_score += 12
                findings.append(
                    f"Quality dropped {quality_delta:.1f} points below subscriber's average "
                    f"({avg_q:.1f} → {quality}) — degradation trend"
                )
                sla_compliant = False
                recommendations.append("Check if this subscriber's region has degraded coverage")
            elif quality_delta > 0.8:
                risk_score += 5
                findings.append(
                    f"Quality {quality_delta:.1f} points below subscriber's average ({avg_q:.1f})"
                )

            baseline_drop = profile.get("dropped_call_ratio", 0)
            if baseline_drop > self.SLA_DROP_RATE_MAX:
                risk_score += 8
                findings.append(
                    f"Subscriber has a {baseline_drop:.1%} drop rate — "
                    f"chronic QoS issue likely"
                )
                recommendations.append("Review coverage for this subscriber's frequent locations")

        if not recommendations:
            recommendations.append("Service quality within acceptable parameters")

        return {
            "risk_score": self._clamp_score(risk_score),
            "confidence": round(min(0.95, 0.65 + risk_score / 200), 2),
            "findings": findings,
            "recommendations": recommendations,
            "qos_grade": qos_grade,
            "sla_compliant": sla_compliant,
        }
