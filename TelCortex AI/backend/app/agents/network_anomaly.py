import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)


class NetworkAnomalyAgent(BaseAgent):
    agent_type = "network_anomaly"
    description = "Detects network infrastructure anomalies including signal degradation, tower failures, and congestion patterns"

    SIGNAL_CRITICAL = -100
    SIGNAL_WARNING = -90
    QUALITY_CRITICAL = 1.5
    QUALITY_WARNING = 2.5
    LATENCY_WARNING = 80
    DROP_RATE_WARNING = 0.08

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.SIGNAL_CRITICAL = cfg.get("SIGNAL_CRITICAL", self.SIGNAL_CRITICAL)
            self.SIGNAL_WARNING = cfg.get("SIGNAL_WARNING", self.SIGNAL_WARNING)
            self.QUALITY_CRITICAL = cfg.get("QUALITY_CRITICAL", self.QUALITY_CRITICAL)
            self.QUALITY_WARNING = cfg.get("QUALITY_WARNING", self.QUALITY_WARNING)
            self.LATENCY_WARNING = cfg.get("LATENCY_WARNING", self.LATENCY_WARNING)
            self.DROP_RATE_WARNING = cfg.get("DROP_RATE_WARNING", self.DROP_RATE_WARNING)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    def get_system_prompt(self) -> str:
        return (
            "You are a telecom network anomaly detection AI agent. Analyze CDR data for "
            "network infrastructure issues: signal degradation, tower failures, handoff problems, "
            "congestion, and coverage gaps. If subscriber history is provided, determine "
            "whether the issue is subscriber-specific or tower-wide. "
            "Return JSON with: risk_score (0-100), confidence (0-1), "
            "findings (list of strings), recommendations (list of strings), "
            "anomaly_type (string or null)."
        )

    def build_analysis_prompt(self, cdr: dict, profile: dict = None) -> str:
        prompt = (
            f"Analyze this CDR for network anomalies:\n"
            f"Tower: {cdr['cell_tower_id']}, Signal: {cdr['signal_strength']}dBm\n"
            f"Call Quality: {cdr['call_quality_score']}/5.0\n"
            f"Status: {cdr['status']}, Duration: {cdr['duration_seconds']}s\n"
            f"Type: {cdr['call_type']}, Data Usage: {cdr['data_usage_mb']}MB\n"
            f"Time: {cdr['start_time']}"
        )
        if profile and profile.get("total_records", 0) >= 3:
            prompt += (
                f"\n\nSubscriber history:\n"
                f"Avg signal: {profile['avg_signal_strength']:.1f}dBm, Avg quality: {profile['avg_quality_score']:.1f}\n"
                f"Drop ratio: {profile['dropped_call_ratio']:.1%}, Usual towers: {', '.join(profile.get('frequent_towers', [])[:3])}"
            )
        return prompt

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()
        risk_score = 0.0
        findings = []
        recommendations = []
        anomaly_type = None

        signal = cdr.get("signal_strength", 0)
        quality = cdr.get("call_quality_score", 5.0)
        status = cdr.get("status", "completed")
        tower = cdr.get("cell_tower_id", "")
        call_type = cdr.get("call_type", "voice")
        data_usage = cdr.get("data_usage_mb", 0)
        duration = cdr.get("duration_seconds", 0)

        if signal < self.SIGNAL_CRITICAL:
            risk_score += 35
            findings.append(f"Critical signal strength: {signal}dBm on tower {tower}")
            anomaly_type = "signal_degradation"
            recommendations.append(f"Inspect tower {tower} hardware and antenna alignment")
        elif signal < self.SIGNAL_WARNING:
            risk_score += 15
            findings.append(f"Weak signal: {signal}dBm on tower {tower}")
            recommendations.append(f"Monitor tower {tower} for further degradation")

        if quality < self.QUALITY_CRITICAL:
            risk_score += 30
            findings.append(f"Critical call quality score: {quality}/5.0")
            if not anomaly_type:
                anomaly_type = "quality_degradation"
            recommendations.append("Investigate codec and backhaul capacity")
        elif quality < self.QUALITY_WARNING:
            risk_score += 10
            findings.append(f"Below-average call quality: {quality}/5.0")

        if status == "dropped":
            risk_score += 25
            findings.append(f"Call dropped after {duration}s on tower {tower}")
            if not anomaly_type:
                anomaly_type = "call_drop"
            recommendations.append("Check handoff configuration between adjacent towers")
        elif status == "failed":
            risk_score += 30
            findings.append(f"Call failed to establish on tower {tower}")
            if not anomaly_type:
                anomaly_type = "connection_failure"
            recommendations.append("Verify tower capacity and check for hardware faults")

        if call_type == "data" and data_usage > 0 and duration > 0:
            throughput = (data_usage * 8) / duration
            if throughput < 0.5:
                risk_score += 15
                findings.append(f"Very low data throughput: {throughput:.2f} Mbps")
                if not anomaly_type:
                    anomaly_type = "congestion"
                recommendations.append("Investigate backhaul capacity and network congestion")

        if signal < self.SIGNAL_WARNING and quality < self.QUALITY_WARNING and status != "completed":
            risk_score += 10
            findings.append("Multiple concurrent anomaly indicators — possible tower malfunction")
            recommendations.append("Dispatch field technician for on-site inspection")

        # --- Profile-based analysis ---
        if profile and profile.get("total_records", 0) >= 3:
            avg_signal = profile.get("avg_signal_strength", -70)
            signal_drop = avg_signal - signal
            if signal_drop > 20:
                risk_score += 10
                findings.append(
                    f"Signal {signal_drop:.0f}dB weaker than subscriber's average ({avg_signal:.0f}dBm) — "
                    f"possible localized tower issue"
                )
                if not anomaly_type:
                    anomaly_type = "subscriber_signal_drop"

            baseline_drop_ratio = profile.get("dropped_call_ratio", 0)
            if status in ("dropped", "failed") and baseline_drop_ratio < 0.03:
                risk_score += 8
                findings.append(
                    f"This subscriber rarely drops calls ({baseline_drop_ratio:.1%}) — "
                    f"tower {tower} may have a new issue"
                )
                recommendations.append(f"Correlate with other subscribers on tower {tower}")

            freq_towers = profile.get("frequent_towers", [])
            if tower not in freq_towers and signal < self.SIGNAL_WARNING:
                risk_score += 5
                findings.append(f"Poor signal on unfamiliar tower {tower} — possible coverage gap")

        if not findings:
            findings.append("Network parameters within normal operating range")
            recommendations.append("No immediate action required")

        return {
            "risk_score": self._clamp_score(risk_score),
            "confidence": round(min(0.95, 0.55 + risk_score / 150), 2),
            "findings": findings,
            "recommendations": recommendations,
            "anomaly_type": anomaly_type,
        }
