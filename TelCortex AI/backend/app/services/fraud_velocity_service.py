"""Multi-CDR fraud velocity detection.

The per-CDR fraud_detection agent only looks at single calls in isolation.
Real fraud patterns — SIM-box, Wangiri, IMEI sharing — only become visible
when you correlate hundreds of CDRs from the same caller/device.

This service runs post-batch and produces high-confidence fraud alerts that
the single-CDR agent provably cannot find.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta

from app.extensions import db, socketio
from app.models.alert import Alert
from app.models.cdr import CDRRecord
from app.services.action_engine import evaluate_actions
from app.services.agent_config_service import get_config

logger = logging.getLogger(__name__)

# Velocity thresholds (industry benchmarks)
SIM_BOX_MIN_CALLS = 15            # >15 calls to premium prefixes within window
SIM_BOX_AVG_DURATION_MAX = 30     # avg call duration < 30 seconds
SIM_BOX_WINDOW_HOURS = 1

WANGIRI_MIN_CALLS = 20            # >20 short calls dropped within window
WANGIRI_DURATION_MAX = 5          # duration < 5 seconds (1 ring)
WANGIRI_WINDOW_HOURS = 1

IMEI_SHARING_MIN_SIMS = 3         # 1 IMEI shared by >3 different IMSIs in batch


def _create_velocity_alert(
    title: str,
    description: str,
    fraud_type: str,
    severity: str,
    metadata: dict,
    batch_id: str | None = None,
) -> Alert:
    """Create a fraud alert with all metadata; auto-trigger remediation if applicable."""
    alert = Alert(
        agent_type="fraud_detection",
        severity=severity,
        title=title[:200],
        description=description,
        cdr_id=metadata.get("primary_cdr_id"),
        metadata_json={
            **metadata,
            "fraud_type": fraud_type,
            "detection_source": "fraud_velocity",
        },
        batch_id=batch_id,
    )
    db.session.add(alert)
    db.session.flush()
    return alert


def detect_sim_box_velocity(batch_id: str) -> list[Alert]:
    """SIM-box pattern: same caller > 15 calls to premium prefixes with avg duration < 30s in 1 hour."""
    fraud_config = get_config("fraud_detection")
    premium_prefixes = fraud_config.get("PREMIUM_PREFIXES", ["+900", "+976", "+809", "+284", "+649"])

    cdrs = (
        CDRRecord.query
        .filter(CDRRecord.batch_id == batch_id, CDRRecord.call_type == "voice")
        .all()
    )
    if not cdrs:
        return []

    # Group by caller, only premium destinations
    premium_calls: dict[str, list[CDRRecord]] = defaultdict(list)
    for cdr in cdrs:
        callee = cdr.callee_number or ""
        if any(callee.startswith(p) for p in premium_prefixes):
            premium_calls[cdr.caller_number or ""].append(cdr)

    alerts: list[Alert] = []
    for caller, calls in premium_calls.items():
        if not caller or len(calls) < SIM_BOX_MIN_CALLS:
            continue
        avg_duration = sum(c.duration_seconds or 0 for c in calls) / len(calls)
        if avg_duration > SIM_BOX_AVG_DURATION_MAX:
            continue

        # Time-window check: collapse calls into 1-hour buckets and pick the busiest
        time_buckets: dict[datetime, int] = defaultdict(int)
        for c in calls:
            if not c.start_time:
                continue
            bucket = c.start_time.replace(minute=0, second=0, microsecond=0)
            time_buckets[bucket] += 1

        peak_calls = max(time_buckets.values()) if time_buckets else len(calls)
        if peak_calls < SIM_BOX_MIN_CALLS:
            continue

        total_billing = sum(c.billing_amount or 0 for c in calls)
        unique_destinations = len({c.callee_number for c in calls})
        primary_cdr = calls[0]

        alerts.append(_create_velocity_alert(
            title=f"SIM-Box Fraud Velocity: {caller} placed {len(calls)} premium calls",
            description=(
                f"Caller {caller} made {len(calls)} calls to premium-rate numbers in this batch "
                f"(peak {peak_calls} calls/hour), avg duration {avg_duration:.1f}s across "
                f"{unique_destinations} destinations. Total billing impact: ₹{total_billing:.2f}. "
                f"This is a classic SIM-box gateway pattern — a single physical device routing many "
                f"international calls through a local SIM to bypass interconnect charges."
            ),
            fraud_type="sim_box",
            severity="critical",
            metadata={
                "caller": caller,
                "call_count": len(calls),
                "peak_calls_per_hour": peak_calls,
                "avg_duration_seconds": round(avg_duration, 1),
                "unique_destinations": unique_destinations,
                "estimated_loss": round(total_billing * 5, 2),  # 5x prevented future loss
                "billing_amount": round(total_billing, 2),
                "impacted_subscribers": 1,
                "primary_cdr_id": primary_cdr.id,
                "confidence": 0.92,
                "boosted_risk": 88,
            },
            batch_id=batch_id,
        ))

    return alerts


def detect_wangiri(batch_id: str) -> list[Alert]:
    """Wangiri: same caller > 20 calls of <5s that are dropped (1-ring fraud)."""
    cdrs = (
        CDRRecord.query
        .filter(CDRRecord.batch_id == batch_id, CDRRecord.call_type == "voice")
        .all()
    )
    if not cdrs:
        return []

    short_drops: dict[str, list[CDRRecord]] = defaultdict(list)
    for cdr in cdrs:
        if (
            (cdr.duration_seconds or 0) < WANGIRI_DURATION_MAX
            and cdr.status == "dropped"
        ):
            short_drops[cdr.caller_number or ""].append(cdr)

    alerts: list[Alert] = []
    for caller, calls in short_drops.items():
        if not caller or len(calls) < WANGIRI_MIN_CALLS:
            continue

        time_buckets: dict[datetime, int] = defaultdict(int)
        unique_callees = set()
        for c in calls:
            if c.start_time:
                bucket = c.start_time.replace(minute=0, second=0, microsecond=0)
                time_buckets[bucket] += 1
            if c.callee_number:
                unique_callees.add(c.callee_number)

        peak = max(time_buckets.values()) if time_buckets else len(calls)
        if peak < WANGIRI_MIN_CALLS:
            continue

        primary_cdr = calls[0]
        alerts.append(_create_velocity_alert(
            title=f"Wangiri Fraud: {caller} placed {len(calls)} 1-ring calls",
            description=(
                f"Caller {caller} placed {len(calls)} calls that were dropped after less than 5 seconds, "
                f"hitting {len(unique_callees)} different subscribers (peak {peak} calls/hour). "
                f"This is the Wangiri scam pattern: fraudsters drop calls after 1 ring so victims call "
                f"the missed number back — which routes to a premium-rate destination charging ₹50-200/min. "
                f"Block immediately to protect subscribers."
            ),
            fraud_type="wangiri",
            severity="critical",
            metadata={
                "caller": caller,
                "drop_call_count": len(calls),
                "peak_calls_per_hour": peak,
                "unique_victims": len(unique_callees),
                "impacted_subscribers": len(unique_callees),
                "estimated_loss": round(len(unique_callees) * 100, 2),  # avg ₹100 per victim
                "primary_cdr_id": primary_cdr.id,
                "confidence": 0.90,
                "boosted_risk": 85,
            },
            batch_id=batch_id,
        ))

    return alerts


def detect_imei_sharing(batch_id: str) -> list[Alert]:
    """IMEI sharing: same IMEI used by >3 different IMSIs in same batch (physical SIM-box)."""
    cdrs = (
        CDRRecord.query
        .filter(
            CDRRecord.batch_id == batch_id,
            CDRRecord.imei.isnot(None),
            CDRRecord.imsi.isnot(None),
        )
        .all()
    )
    if not cdrs:
        return []

    # Map IMEI -> set of IMSIs
    imei_to_imsis: dict[str, set[str]] = defaultdict(set)
    imei_to_cdrs: dict[str, list[CDRRecord]] = defaultdict(list)
    for cdr in cdrs:
        if cdr.imei and cdr.imsi:
            imei_to_imsis[cdr.imei].add(cdr.imsi)
            imei_to_cdrs[cdr.imei].append(cdr)

    alerts: list[Alert] = []
    for imei, imsis in imei_to_imsis.items():
        if len(imsis) < IMEI_SHARING_MIN_SIMS:
            continue

        related_cdrs = imei_to_cdrs[imei]
        unique_callers = {c.caller_number for c in related_cdrs}
        towers = {c.cell_tower_id for c in related_cdrs}
        primary_cdr = related_cdrs[0]

        alerts.append(_create_velocity_alert(
            title=f"IMEI Sharing: 1 device used by {len(imsis)} SIMs",
            description=(
                f"IMEI {imei} appears with {len(imsis)} different IMSIs in this batch across "
                f"{len(towers)} tower(s) and {len(unique_callers)} different caller numbers. "
                f"A single physical device legitimately carries one SIM at a time — multiple IMSIs on "
                f"one IMEI is a physical SIM-box gateway indicator. Investigate and block."
            ),
            fraud_type="sim_box",
            severity="critical",
            metadata={
                "imei": imei,
                "imsi_count": len(imsis),
                "imsis": list(imsis)[:10],
                "caller_count": len(unique_callers),
                "tower_count": len(towers),
                "cdr_count": len(related_cdrs),
                "impacted_subscribers": len(unique_callers),
                "estimated_loss": round(len(related_cdrs) * 50, 2),
                "primary_cdr_id": primary_cdr.id,
                "confidence": 0.95,
                "boosted_risk": 92,
            },
            batch_id=batch_id,
        ))

    return alerts


def run_velocity_analysis(batch_id: str) -> dict:
    """Run all three velocity detectors over a batch, create alerts, trigger remediation."""
    if not batch_id:
        return {"alerts_created": 0, "by_type": {}}

    sim_box_alerts = detect_sim_box_velocity(batch_id)
    wangiri_alerts = detect_wangiri(batch_id)
    imei_alerts = detect_imei_sharing(batch_id)

    all_alerts = sim_box_alerts + wangiri_alerts + imei_alerts
    if not all_alerts:
        return {"alerts_created": 0, "by_type": {}}

    db.session.commit()

    # Wire each velocity alert through the action engine so high-confidence ones auto-execute
    for alert in all_alerts:
        try:
            class _FakeAgentResult:
                pass
            fake = _FakeAgentResult()
            fake.risk_score = (alert.metadata_json or {}).get("boosted_risk", 80)
            fake.confidence = (alert.metadata_json or {}).get("confidence", 0.9)
            evaluate_actions(alert, agent_result=fake)
        except Exception:
            logger.exception("Failed to evaluate actions for velocity alert %d", alert.id)

        socketio.emit("alert_event", {
            "type": "new_alert",
            "alert": alert.to_dict(),
        })

    by_type = {
        "sim_box": len(sim_box_alerts),
        "wangiri": len(wangiri_alerts),
        "imei_sharing": len(imei_alerts),
    }

    socketio.emit("velocity_event", {
        "type": "velocity_completed",
        "batch_id": batch_id,
        "alerts_created": len(all_alerts),
        "by_type": by_type,
    })

    logger.info(
        "Fraud velocity analysis for batch %s: %d alerts (sim_box=%d, wangiri=%d, imei=%d)",
        batch_id, len(all_alerts), by_type["sim_box"], by_type["wangiri"], by_type["imei_sharing"],
    )

    return {
        "alerts_created": len(all_alerts),
        "by_type": by_type,
    }
