# -*- coding: utf-8 -*-
import logging
from app.agents.base import BaseAgent

logger = logging.getLogger(__name__)

_LOG = "[NETWORK_AGENT]"


class NetworkAnomalyAgent(BaseAgent):
    agent_type = "network_anomaly"
    description = (
        "Detects network infrastructure anomalies including signal degradation, "
        "tower failures, and congestion patterns"
    )

    # ---- configurable thresholds (used for anomaly classification) ----
    SIGNAL_CRITICAL   = -100
    SIGNAL_WARNING    = -90
    QUALITY_CRITICAL  = 1.5
    QUALITY_WARNING   = 2.5
    LATENCY_WARNING   = 80
    DROP_RATE_WARNING = 0.08

    def _load_thresholds(self):
        try:
            from app.services.agent_config_service import get_config
            cfg = get_config(self.agent_type)
            self.SIGNAL_CRITICAL  = cfg.get("SIGNAL_CRITICAL",  self.SIGNAL_CRITICAL)
            self.SIGNAL_WARNING   = cfg.get("SIGNAL_WARNING",   self.SIGNAL_WARNING)
            self.QUALITY_CRITICAL = cfg.get("QUALITY_CRITICAL", self.QUALITY_CRITICAL)
            self.QUALITY_WARNING  = cfg.get("QUALITY_WARNING",  self.QUALITY_WARNING)
            self.LATENCY_WARNING  = cfg.get("LATENCY_WARNING",  self.LATENCY_WARNING)
            self.DROP_RATE_WARNING = cfg.get("DROP_RATE_WARNING", self.DROP_RATE_WARNING)
        except Exception:
            logger.debug("Using class defaults for %s", self.agent_type)

    # ---- LLM path (unchanged) ----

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
                f"Avg signal: {profile['avg_signal_strength']:.1f}dBm, "
                f"Avg quality: {profile['avg_quality_score']:.1f}\n"
                f"Drop ratio: {profile['dropped_call_ratio']:.1%}, "
                f"Usual towers: {', '.join(profile.get('frequent_towers', [])[:3])}"
            )
        return prompt

    # ---- Rule-based path: scoring delegated to PredictionService ----

    def rule_based_analysis(self, cdr: dict, profile: dict = None) -> dict:
        self._load_thresholds()

        tower_id    = cdr.get("cell_tower_id", "")
        operator_id = cdr.get("operator_id", "default")

        signal     = float(cdr.get("signal_strength", -70) or -70)
        quality    = float(cdr.get("call_quality_score", 5.0) or 5.0)
        status     = cdr.get("status", "completed")
        duration   = float(cdr.get("duration_seconds", 0) or 0)
        call_type  = cdr.get("call_type", "voice")
        data_usage = float(cdr.get("data_usage_mb", 0) or 0)

        # ------------------------------------------------------------------
        # 1. Get tower-failure score from PredictionService
        #    CDR-derived metrics are passed as network_metrics so the rule
        #    engine inside prediction_service has the same view as this agent.
        # ------------------------------------------------------------------
        from app.services.prediction_service import get_prediction_service
        svc = get_prediction_service()

        # Map CDR fields to the tower-failure metrics schema
        cdr_drop_flag = 1 if status in ("dropped", "failed") else 0
        network_metrics = {
            "signal_strength_dbm":     signal,
            "drop_rate":               float(cdr_drop_flag),
            "packet_loss_pct":         100.0 * cdr_drop_flag if status == "failed" else 0.0,
            "connection_failures_1h":  cdr_drop_flag,
        }

        tower_pred = svc.predict_tower_failure(tower_id, operator_id, network_metrics)

        tower_prob   = float(tower_pred.get("probability", 0.0))
        tower_source = tower_pred.get("source", "Rule Engine")
        tower_ver    = tower_pred.get("model_version", "N/A")
        tower_status = tower_pred.get("status", "ok")

        if tower_status in ("error", "unavailable"):
            logger.warning(
                "%s predict_tower_failure returned status=%s for tower=%s",
                _LOG, tower_status, tower_id,
            )

        # ------------------------------------------------------------------
        # 2. For data calls with low throughput, also check for congestion.
        #    The higher of the two probabilities becomes the final score.
        # ------------------------------------------------------------------
        cong_prob   = 0.0
        cong_source = None
        cong_ver    = None

        if call_type == "data" and data_usage > 0 and duration > 0:
            throughput_mbps = (data_usage * 8.0) / max(duration, 1.0)
            if throughput_mbps < 0.5:
                cong_pred   = svc.predict_congestion(tower_id, operator_id, horizon_hours=1)
                cong_prob   = float(cong_pred.get("probability", 0.0))
                cong_source = cong_pred.get("source")
                cong_ver    = cong_pred.get("model_version", "N/A")
                cong_status = cong_pred.get("status", "ok")
                if cong_status in ("error", "unavailable"):
                    logger.warning(
                        "%s predict_congestion returned status=%s for tower=%s",
                        _LOG, cong_status, tower_id,
                    )

        # Final score is the dominant prediction
        use_congestion = cong_prob > tower_prob
        probability  = cong_prob if use_congestion else tower_prob
        source       = (cong_source or "Rule Engine") if use_congestion else tower_source
        model_version = cong_ver if (use_congestion and cong_ver) else tower_ver
        risk_score   = probability * 100

        # Confidence: average the two when both were computed, else use tower
        if cong_prob > 0:
            raw_conf = (tower_pred.get("confidence", 50) + cong_pred.get("confidence", 50)) / 2.0
        else:
            raw_conf = float(tower_pred.get("confidence", 50))
        confidence = raw_conf / 100.0

        # ------------------------------------------------------------------
        # 3. CDR-level context: anomaly classification, findings,
        #    recommendations.  Checks classify the CDR -- no scoring.
        # ------------------------------------------------------------------
        findings      = []
        recommendations = []
        anomaly_type  = None

        # Signal degradation
        if signal < self.SIGNAL_CRITICAL:
            findings.append(f"Critical signal strength: {signal:.0f}dBm on tower {tower_id}")
            anomaly_type = "signal_degradation"
            recommendations.append(
                f"Inspect tower {tower_id} hardware and antenna alignment"
            )
        elif signal < self.SIGNAL_WARNING:
            findings.append(f"Weak signal: {signal:.0f}dBm on tower {tower_id}")
            recommendations.append(f"Monitor tower {tower_id} for further degradation")

        # Call quality
        if quality < self.QUALITY_CRITICAL:
            findings.append(f"Critical call quality score: {quality}/5.0")
            if not anomaly_type:
                anomaly_type = "quality_degradation"
            recommendations.append("Investigate codec and backhaul capacity")
        elif quality < self.QUALITY_WARNING:
            findings.append(f"Below-average call quality: {quality}/5.0")

        # Call status
        if status == "dropped":
            findings.append(f"Call dropped after {duration:.0f}s on tower {tower_id}")
            if not anomaly_type:
                anomaly_type = "call_drop"
            recommendations.append(
                "Check handoff configuration between adjacent towers"
            )
        elif status == "failed":
            findings.append(f"Call failed to establish on tower {tower_id}")
            if not anomaly_type:
                anomaly_type = "connection_failure"
            recommendations.append(
                "Verify tower capacity and check for hardware faults"
            )

        # Congestion (low throughput on data call)
        if call_type == "data" and data_usage > 0 and duration > 0:
            throughput_mbps = (data_usage * 8.0) / max(duration, 1.0)
            if throughput_mbps < 0.5:
                findings.append(f"Very low data throughput: {throughput_mbps:.2f} Mbps")
                if not anomaly_type:
                    anomaly_type = "congestion"
                recommendations.append(
                    "Investigate backhaul capacity and network congestion"
                )

        # Compound multiple anomalies
        if signal < self.SIGNAL_WARNING and quality < self.QUALITY_WARNING and status != "completed":
            findings.append(
                "Multiple concurrent anomaly indicators -- possible tower malfunction"
            )
            recommendations.append("Dispatch field technician for on-site inspection")

        # Profile-based deviations
        if profile and profile.get("total_records", 0) >= 3:
            avg_signal = profile.get("avg_signal_strength", -70)
            signal_drop = avg_signal - signal
            if signal_drop > 20:
                findings.append(
                    f"Signal {signal_drop:.0f}dB weaker than subscriber's average "
                    f"({avg_signal:.0f}dBm) -- possible localized tower issue"
                )
                if not anomaly_type:
                    anomaly_type = "subscriber_signal_drop"

            baseline_drop_ratio = profile.get("dropped_call_ratio", 0)
            if status in ("dropped", "failed") and baseline_drop_ratio < 0.03:
                findings.append(
                    f"Subscriber rarely drops calls ({baseline_drop_ratio:.1%}) -- "
                    f"tower {tower_id} may have a new issue"
                )
                recommendations.append(
                    f"Correlate with other subscribers on tower {tower_id}"
                )

            freq_towers = profile.get("frequent_towers", [])
            if tower_id not in freq_towers and signal < self.SIGNAL_WARNING:
                findings.append(
                    f"Poor signal on unfamiliar tower {tower_id} -- possible coverage gap"
                )

        # ------------------------------------------------------------------
        # 4. Merge ML-model drivers (XGBoost feature importances only)
        # ------------------------------------------------------------------
        for pred in [tower_pred, cong_pred if cong_prob > 0 else {}]:
            src = pred.get("source", "")
            if src not in ("Rule Engine", "Unavailable", ""):
                for driver in pred.get("drivers", []):
                    findings.append(f"[{src}] {driver}")

        if not findings:
            findings.append("Network parameters within normal operating range")
            recommendations.append("No immediate action required")

        return {
            "risk_score":        self._clamp_score(risk_score),
            "confidence":        round(min(0.95, confidence), 4),
            "findings":          findings,
            "recommendations":   recommendations,
            "anomaly_type":      anomaly_type,
            "prediction_source": source,
            "model_version":     model_version,
        }
