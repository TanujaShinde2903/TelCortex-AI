import math
import logging
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func
from app.extensions import db
from app.models.network_metric import NetworkMetric
from app.models.agent_result import AgentResult
from app.models.alert import Alert

logger = logging.getLogger(__name__)

ZSCORE_THRESHOLD = 2.0
DEGRADATION_WINDOWS = 3
FRAUD_SPIKE_MULTIPLIER = 3.0
REVENUE_LOSS_THRESHOLD = 500.0
WINDOW_MINUTES = 10


def _mean(vals):
    return sum(vals) / len(vals) if vals else 0.0


def _stddev(vals, mean_val=None):
    if len(vals) < 2:
        return 0.0
    m = mean_val if mean_val is not None else _mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def _zscore(value, mean_val, std_val):
    if std_val == 0:
        return 0.0
    return (value - mean_val) / std_val


def analyze_tower_trends(batch_id: str) -> dict:
    """Detect z-score anomalies and degradation trends per tower using NetworkMetric history."""
    cutoff = datetime.utcnow() - timedelta(hours=24)

    batch_metrics = NetworkMetric.query.filter_by(batch_id=batch_id).all()
    if not batch_metrics:
        return {"anomalies": 0, "degradations": 0}

    tower_ids = list({m.cell_tower_id for m in batch_metrics})

    history = (
        NetworkMetric.query
        .filter(
            NetworkMetric.cell_tower_id.in_(tower_ids),
            NetworkMetric.timestamp >= cutoff,
        )
        .order_by(NetworkMetric.timestamp)
        .all()
    )

    tower_history = defaultdict(list)
    for m in history:
        tower_history[m.cell_tower_id].append(m)

    batch_lookup = defaultdict(list)
    for m in batch_metrics:
        batch_lookup[m.cell_tower_id].append(m)

    anomalies_found = 0
    degradations_found = 0
    new_alerts = []

    metric_fields = [
        ("avg_signal_strength", "Signal Strength", "dBm"),
        ("dropped_call_rate", "Dropped Call Rate", "%"),
        ("avg_latency_ms", "Latency", "ms"),
        ("data_throughput_mbps", "Throughput", "Mbps"),
    ]

    for tower_id in tower_ids:
        hist = tower_history.get(tower_id, [])
        if len(hist) < 3:
            continue

        for field, label, unit in metric_fields:
            values = [getattr(m, field, 0) or 0 for m in hist]
            mean_val = _mean(values)
            std_val = _stddev(values, mean_val)

            current_metrics = batch_lookup.get(tower_id, [])
            for cm in current_metrics:
                val = getattr(cm, field, 0) or 0
                z = _zscore(val, mean_val, std_val)

                if abs(z) > ZSCORE_THRESHOLD:
                    direction = "above" if z > 0 else "below"
                    anomalies_found += 1
                    new_alerts.append(Alert(
                        agent_type="timeseries_analyzer",
                        severity="high" if abs(z) > 3.0 else "medium",
                        title=f"Tower {tower_id}: {label} z-score anomaly ({z:+.1f})",
                        description=(
                            f"Tower {tower_id} shows {label} significantly {direction} normal.\n"
                            f"  Current: {val:.1f} {unit}\n"
                            f"  24h mean: {mean_val:.1f} {unit} (std: {std_val:.2f})\n"
                            f"  Z-score: {z:+.2f} (threshold: {ZSCORE_THRESHOLD})"
                        ),
                        metadata_json={
                            "trend_type": "zscore_anomaly",
                            "tower_id": tower_id,
                            "metric": field,
                            "value": round(val, 2),
                            "mean": round(mean_val, 2),
                            "stddev": round(std_val, 3),
                            "zscore": round(z, 2),
                        },
                        batch_id=batch_id,
                    ))

        signal_vals = [getattr(m, "avg_signal_strength", 0) or 0 for m in hist]
        if len(signal_vals) >= DEGRADATION_WINDOWS:
            tail = signal_vals[-DEGRADATION_WINDOWS:]
            declining = all(tail[i] > tail[i + 1] for i in range(len(tail) - 1))
            if declining:
                drop = tail[0] - tail[-1]
                degradations_found += 1
                new_alerts.append(Alert(
                    agent_type="timeseries_analyzer",
                    severity="high",
                    title=f"Tower {tower_id}: Signal strength degrading over {DEGRADATION_WINDOWS} windows",
                    description=(
                        f"Signal strength at tower {tower_id} has declined for "
                        f"{DEGRADATION_WINDOWS} consecutive measurement windows.\n"
                        f"  From: {tail[0]:.1f} dBm → To: {tail[-1]:.1f} dBm (drop: {drop:.1f} dBm)\n"
                        f"  Action: Inspect tower hardware and antenna alignment."
                    ),
                    metadata_json={
                        "trend_type": "signal_degradation",
                        "tower_id": tower_id,
                        "windows": DEGRADATION_WINDOWS,
                        "signal_start": round(tail[0], 1),
                        "signal_end": round(tail[-1], 1),
                        "drop": round(drop, 1),
                    },
                    batch_id=batch_id,
                ))

    if new_alerts:
        db.session.add_all(new_alerts)
        db.session.commit()

        from app.services.action_engine import evaluate_actions
        for alert in new_alerts:
            try:
                evaluate_actions(alert)
            except Exception:
                logger.exception("Action evaluation failed for timeseries alert %d", alert.id)

    logger.info(
        "Tower trends: batch %s — %d anomalies, %d degradations",
        batch_id, anomalies_found, degradations_found,
    )
    return {"anomalies": anomalies_found, "degradations": degradations_found}


def analyze_fraud_spikes(batch_id: str) -> dict:
    """Detect spikes in fraud agent results using a sliding-window approach."""
    cutoff = datetime.utcnow() - timedelta(hours=24)

    fraud_results = (
        AgentResult.query
        .filter(
            AgentResult.agent_type == "fraud_detection",
            AgentResult.status == "completed",
            AgentResult.risk_score >= 50,
            AgentResult.created_at >= cutoff,
        )
        .order_by(AgentResult.created_at)
        .all()
    )

    if not fraud_results:
        return {"spikes": 0}

    windows = defaultdict(int)
    for r in fraud_results:
        ts = r.created_at or datetime.utcnow()
        bucket = ts.replace(
            minute=(ts.minute // WINDOW_MINUTES) * WINDOW_MINUTES,
            second=0, microsecond=0,
        )
        windows[bucket] += 1

    if len(windows) < 2:
        return {"spikes": 0}

    counts = list(windows.values())
    avg_count = _mean(counts)

    spikes_found = 0
    new_alerts = []

    for window_ts, count in windows.items():
        if avg_count > 0 and count >= avg_count * FRAUD_SPIKE_MULTIPLIER:
            spikes_found += 1
            new_alerts.append(Alert(
                agent_type="timeseries_analyzer",
                severity="critical",
                title=f"Fraud spike: {count} high-risk events in {WINDOW_MINUTES}min window",
                description=(
                    f"Detected {count} fraud events (risk >= 50) in the {WINDOW_MINUTES}-minute "
                    f"window starting at {window_ts.isoformat()}.\n"
                    f"  Average per window: {avg_count:.1f}\n"
                    f"  Spike multiplier: {count / avg_count:.1f}x (threshold: {FRAUD_SPIKE_MULTIPLIER}x)\n"
                    f"  Action: Investigate coordinated fraud activity."
                ),
                metadata_json={
                    "trend_type": "fraud_spike",
                    "window_start": window_ts.isoformat(),
                    "count": count,
                    "avg_count": round(avg_count, 1),
                    "multiplier": round(count / avg_count, 1),
                },
                batch_id=batch_id,
            ))

    if new_alerts:
        db.session.add_all(new_alerts)
        db.session.commit()

        from app.services.action_engine import evaluate_actions
        for alert in new_alerts:
            try:
                evaluate_actions(alert)
            except Exception:
                logger.exception("Action evaluation failed for fraud spike alert %d", alert.id)

    logger.info("Fraud spikes: batch %s — %d spikes detected", batch_id, spikes_found)
    return {"spikes": spikes_found}


def analyze_revenue_trends(batch_id: str) -> dict:
    """Flag if estimated revenue loss in recent windows exceeds threshold."""
    cutoff = datetime.utcnow() - timedelta(hours=24)

    rev_results = (
        AgentResult.query
        .filter(
            AgentResult.agent_type == "revenue_leakage",
            AgentResult.status == "completed",
            AgentResult.risk_score >= 25,
            AgentResult.created_at >= cutoff,
        )
        .order_by(AgentResult.created_at)
        .all()
    )

    if not rev_results:
        return {"revenue_alerts": 0, "total_estimated_loss": 0}

    windows = defaultdict(float)
    for r in rev_results:
        ts = r.created_at or datetime.utcnow()
        bucket = ts.replace(
            minute=(ts.minute // WINDOW_MINUTES) * WINDOW_MINUTES,
            second=0, microsecond=0,
        )
        raw = r.raw_analysis or ""
        loss = 0.0
        if "estimated_loss" in raw:
            try:
                import re
                match = re.search(r"estimated_loss['\"]?\s*[:=]\s*([0-9.]+)", raw)
                if match:
                    loss = float(match.group(1))
            except (ValueError, AttributeError):
                pass
        if loss == 0:
            loss = r.risk_score * 2
        windows[bucket] += loss

    total_loss = sum(windows.values())
    revenue_alerts = 0
    new_alerts = []

    for window_ts, loss in windows.items():
        if loss >= REVENUE_LOSS_THRESHOLD:
            revenue_alerts += 1
            new_alerts.append(Alert(
                agent_type="timeseries_analyzer",
                severity="high" if loss >= REVENUE_LOSS_THRESHOLD * 2 else "medium",
                title=f"Revenue loss spike: ${loss:,.0f} estimated in {WINDOW_MINUTES}min window",
                description=(
                    f"Estimated revenue leakage of ${loss:,.2f} detected in the "
                    f"{WINDOW_MINUTES}-minute window starting at {window_ts.isoformat()}.\n"
                    f"  Threshold: ${REVENUE_LOSS_THRESHOLD:,.0f}\n"
                    f"  Total 24h estimated loss: ${total_loss:,.2f}\n"
                    f"  Action: Audit billing pipeline for the affected time range."
                ),
                metadata_json={
                    "trend_type": "revenue_spike",
                    "window_start": window_ts.isoformat(),
                    "estimated_loss": round(loss, 2),
                    "threshold": REVENUE_LOSS_THRESHOLD,
                    "total_24h_loss": round(total_loss, 2),
                },
                batch_id=batch_id,
            ))

    if new_alerts:
        db.session.add_all(new_alerts)
        db.session.commit()

        from app.services.action_engine import evaluate_actions
        for alert in new_alerts:
            try:
                evaluate_actions(alert)
            except Exception:
                logger.exception("Action evaluation failed for revenue alert %d", alert.id)

    logger.info(
        "Revenue trends: batch %s — %d alerts, total loss $%.2f",
        batch_id, revenue_alerts, total_loss,
    )
    return {"revenue_alerts": revenue_alerts, "total_estimated_loss": round(total_loss, 2)}


def run_timeseries_analysis(batch_id: str) -> dict:
    """Orchestrate all time-series analyses for a batch."""
    tower = analyze_tower_trends(batch_id)
    fraud = analyze_fraud_spikes(batch_id)
    revenue = analyze_revenue_trends(batch_id)

    total_findings = (
        tower.get("anomalies", 0)
        + tower.get("degradations", 0)
        + fraud.get("spikes", 0)
        + revenue.get("revenue_alerts", 0)
    )

    return {
        "total_findings": total_findings,
        "tower_trends": tower,
        "fraud_spikes": fraud,
        "revenue_trends": revenue,
    }
