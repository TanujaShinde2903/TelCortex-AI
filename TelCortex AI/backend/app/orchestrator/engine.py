import logging
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Optional
from flask import current_app
from app.extensions import db, socketio
from app.models.cdr import CDRRecord
from app.models.agent_result import AgentResult
from app.models.alert import Alert
from app.models.network_metric import NetworkMetric
from app.agents import AGENT_REGISTRY
from app.services.subscriber_service import (
    get_profile_dict,
    update_profile,
    preload_profiles,
)
from app.services.ticket_service import auto_create_ticket, auto_create_tickets_bulk
from app.services.notification_service import notification_service
from app.services.correlation_engine import correlate_batch as _correlate_batch
from app.services.timeseries_analyzer import run_timeseries_analysis
from app.services.action_engine import evaluate_actions
from app.services.agent_config_service import get_config_record
from app.services.fraud_velocity_service import run_velocity_analysis

logger = logging.getLogger(__name__)

SEVERITY_THRESHOLDS = {
    "critical": 75,
    "high": 50,
    "medium": 25,
}

MICRO_BATCH_SIZE = 100
PROGRESS_EVERY = 25
MAX_AGENT_WORKERS = 4

# Churn scoring runs every N completed batches per operator to keep ML scores fresh.
# Set to 0 to disable. Configurable via CHURN_SCORE_EVERY_N_BATCHES env var.
_CHURN_SCORE_EVERY_N = 5
_batch_counters: dict[str, int] = {}  # {operator_id: completed_batch_count}


def _active_registry():
    """Return the AGENT_REGISTRY filtered to only enabled agents."""
    active = {}
    for agent_type, agent_class in AGENT_REGISTRY.items():
        cfg = get_config_record(agent_type)
        if cfg is None or cfg.is_enabled:
            active[agent_type] = agent_class
    return active


def _run_single_agent(agent_type, agent_class, cdr_data, profile=None, app=None):
    """Run one agent on one CDR dict using fast rule-based analysis.

    Per-CDR processing stays rule-based for real-time streaming performance.
    Ollama/LLM analysis runs once per completed batch via the AI Decision Engine.
    Each ThreadPoolExecutor worker receives the Flask `app` object so it can push
    its own application context.
    """
    try:
        agent = agent_class()
        if app is not None:
            with app.app_context():
                analysis = agent.analyze(cdr_data, profile=profile, use_llm=False)
        else:
            analysis = agent.analyze(cdr_data, profile=profile, use_llm=False)
        return agent_type, analysis, None
    except Exception as e:
        return agent_type, None, e


def _determine_severity(risk_score):
    if risk_score >= SEVERITY_THRESHOLDS["critical"]:
        return "critical"
    elif risk_score >= SEVERITY_THRESHOLDS["high"]:
        return "high"
    return "medium"


def _build_alert(cdr_id, agent_type, analysis, batch_id, cdr_data=None, impacted_subscribers=None):
    risk = analysis.get("risk_score", 0)
    severity = _determine_severity(risk)

    findings = analysis.get("findings", [])
    title = findings[0] if findings else f"{agent_type} detected anomaly (score: {risk})"

    description_parts = []
    for f in findings:
        description_parts.append(f"• {f}")
    if analysis.get("recommendations"):
        description_parts.append("\nRecommendations:")
        for r in analysis["recommendations"]:
            description_parts.append(f"  → {r}")

    extra = {}
    for key in ("fraud_type", "anomaly_type", "leakage_type", "qos_grade", "estimated_loss", "sla_compliant"):
        if key in analysis:
            extra[key] = analysis[key]

    # Add tower context for network/QoS alerts so the UI can show "X subscribers affected"
    if cdr_data:
        if cdr_data.get("cell_tower_id"):
            extra["tower_id"] = cdr_data["cell_tower_id"]
        if cdr_data.get("caller_number"):
            extra["subscriber"] = cdr_data["caller_number"]

    # Impact metric: subscribers affected. For fraud/churn alerts this is typically 1
    # (the flagged subscriber). For network/QoS alerts it is the # of distinct subscribers
    # served by the same tower in this batch.
    if impacted_subscribers is not None:
        extra["impacted_subscribers"] = impacted_subscribers
    else:
        # Default: fraud/churn affects the single subscriber whose CDR triggered the alert
        if agent_type in ("fraud_detection", "churn_prediction", "revenue_leakage"):
            extra["impacted_subscribers"] = 1

    return Alert(
        agent_type=agent_type,
        severity=severity,
        title=title[:200],
        description="\n".join(description_parts),
        cdr_id=cdr_id,
        metadata_json=extra,
        batch_id=batch_id,
        operator_id=(cdr_data.get("operator_id") or "default") if cdr_data else "default",
    )


def _process_cdr_fast(cdr_data, cdr_id, batch_id, use_threads, profile=None, tower_subscriber_count=None):
    """Run all enabled agents on a single CDR. Returns (agent_results, alerts) as dicts — no DB ops.

    `tower_subscriber_count` is a dict {tower_id: distinct_caller_count} precomputed for the batch,
    used to attach `impacted_subscribers` to network/QoS alerts.
    """
    agent_results = []
    alerts = []
    oid = cdr_data.get("operator_id") or "default"

    registry = _active_registry()

    def _impact_for(agent_type: str):
        """Return impacted_subscribers count for this alert given its agent type."""
        if agent_type in ("network_anomaly", "qos_monitor") and tower_subscriber_count:
            tower = cdr_data.get("cell_tower_id")
            if tower:
                return tower_subscriber_count.get(tower, 1)
        # fraud/churn/revenue default to 1 in _build_alert
        return None

    # Capture the real Flask app object before entering the thread pool so each
    # worker thread can push its own app context (required for current_app / LLM).
    try:
        _flask_app = current_app._get_current_object()
    except RuntimeError:
        _flask_app = None

    if use_threads:
        with ThreadPoolExecutor(max_workers=MAX_AGENT_WORKERS) as pool:
            futures = {
                pool.submit(_run_single_agent, atype, aclass, cdr_data, profile, _flask_app): atype
                for atype, aclass in registry.items()
            }
            for future in as_completed(futures):
                agent_type, analysis, error = future.result()
                if error:
                    logger.exception("Agent %s failed on CDR %d", agent_type, cdr_id)
                    agent_results.append(_make_result_dict(cdr_id, agent_type, batch_id, error=error, operator_id=oid))
                else:
                    agent_results.append(_make_result_dict(cdr_id, agent_type, batch_id, analysis=analysis, operator_id=oid))
                    if analysis.get("risk_score", 0) >= SEVERITY_THRESHOLDS["medium"]:
                        alerts.append(_build_alert(
                            cdr_id, agent_type, analysis, batch_id,
                            cdr_data=cdr_data,
                            impacted_subscribers=_impact_for(agent_type),
                        ))
    else:
        for agent_type, agent_class in registry.items():
            try:
                agent = agent_class()
                analysis = agent.analyze(cdr_data, profile=profile, use_llm=False)
                agent_results.append(_make_result_dict(cdr_id, agent_type, batch_id, analysis=analysis, operator_id=oid))
                if analysis.get("risk_score", 0) >= SEVERITY_THRESHOLDS["medium"]:
                    alerts.append(_build_alert(
                        cdr_id, agent_type, analysis, batch_id,
                        cdr_data=cdr_data,
                        impacted_subscribers=_impact_for(agent_type),
                    ))
            except Exception as e:
                logger.exception("Agent %s failed on CDR %d", agent_type, cdr_id)
                agent_results.append(_make_result_dict(cdr_id, agent_type, batch_id, error=e, operator_id=oid))

    return agent_results, alerts


def _make_result_dict(cdr_id, agent_type, batch_id, analysis=None, error=None, operator_id: str = "default"):
    if error:
        return AgentResult(
            cdr_id=cdr_id,
            agent_type=agent_type,
            status="error",
            batch_id=batch_id,
            raw_analysis=str(error),
            operator_id=operator_id,
            engine="error",
        )
    return AgentResult(
        cdr_id=cdr_id,
        agent_type=agent_type,
        status="completed",
        risk_score=analysis.get("risk_score", 0),
        confidence=analysis.get("confidence", 0),
        findings=analysis.get("findings", []),
        recommendations=analysis.get("recommendations", []),
        processing_time_ms=analysis.get("processing_time_ms", 0),
        raw_analysis=str(analysis),
        batch_id=batch_id,
        operator_id=operator_id,
        engine=analysis.get("engine", "rule_based"),
        fallback_reason=analysis.get("fallback_reason"),
        llm_latency_ms=analysis.get("llm_latency_ms", 0),
        rule_latency_ms=analysis.get("rule_latency_ms", 0),
    )


def process_cdr_record(cdr_id: int, batch_id: Optional[str] = None) -> dict:
    """Backwards-compatible single-CDR entry point (used outside of batch flows)."""
    cdr = db.session.get(CDRRecord, cdr_id)
    if not cdr:
        logger.error("CDR record %d not found", cdr_id)
        return {"error": f"CDR {cdr_id} not found"}

    cdr_data = cdr.to_dict()
    profile = get_profile_dict(
        cdr_data.get("caller_number", ""),
        cdr_data.get("operator_id") or "default",
    )
    use_threads = True  # Always run agents in parallel; LLM-first logic is inside each agent
    agent_results, alerts = _process_cdr_fast(cdr_data, cdr_id, batch_id, use_threads, profile=profile)

    risk_scores = [ar.risk_score for ar in agent_results if ar.status == "completed" and ar.risk_score]
    avg_risk = sum(risk_scores) / len(risk_scores) if risk_scores else 0
    was_flagged = len(alerts) > 0

    update_profile(cdr_data, avg_risk=avg_risk, was_flagged=was_flagged)

    db.session.add_all(agent_results)
    db.session.add_all(alerts)
    db.session.commit()

    for ar in agent_results:
        if ar.status == "completed":
            socketio.emit("agent_event", {
                "type": "agent_completed",
                "agent_type": ar.agent_type,
                "cdr_id": cdr_id,
                "batch_id": batch_id,
                "risk_score": ar.risk_score,
                "findings_count": len(ar.findings) if ar.findings else 0,
                "engine": ar.engine or "rule_based",
                "fallback_reason": ar.fallback_reason,
                "processing_time_ms": ar.processing_time_ms,
                "timestamp": time.time(),
            })

    result_by_agent = {ar.agent_type: ar for ar in agent_results if ar.status == "completed"}

    for alert in alerts:
        socketio.emit("alert_event", {
            "type": "new_alert",
            "alert": alert.to_dict(),
            "timestamp": time.time(),
        })

        if alert.severity in ("critical", "high"):
            try:
                ticket = auto_create_ticket(alert)
                socketio.emit("ticket_event", {
                    "type": "ticket_created",
                    "ticket": ticket.to_dict(),
                    "timestamp": time.time(),
                })
            except Exception:
                logger.exception("Failed to auto-create ticket for alert %d", alert.id)

            try:
                notification_service.notify_alert(alert)
            except Exception:
                logger.exception("Notification failed for alert %d", alert.id)

            try:
                ar = result_by_agent.get(alert.agent_type)
                evaluate_actions(alert, agent_result=ar)
            except Exception:
                logger.exception("Action evaluation failed for alert %d", alert.id)

    return {
        at: {"status": "completed"} for at in _active_registry()
    }


def process_batch(batch_id: str) -> dict:
    records = CDRRecord.query.filter_by(batch_id=batch_id).all()
    if not records:
        return {"error": "No records found for batch", "batch_id": batch_id}

    total = len(records)
    processed = 0
    errors = 0
    use_threads = True  # Always run agents in parallel; LLM-first logic is inside each agent

    socketio.emit("batch_event", {
        "type": "batch_started",
        "batch_id": batch_id,
        "total_records": total,
        "timestamp": time.time(),
    })

    cdr_dicts = [(cdr.id, cdr.to_dict()) for cdr in records]
    sample_interval = max(1, total // 30)
    profile_cache: dict = {}

    first_oid = (cdr_dicts[0][1].get("operator_id") or "default") if cdr_dicts else "default"
    for _cid, cd in cdr_dicts[1:]:
        if (cd.get("operator_id") or "default") != first_oid:
            logger.warning(
                "Batch %s: mixed operator_id in CDRs (using %s for subscriber preload)",
                batch_id, first_oid,
            )
            break

    # One-shot DB load: every SubscriberProfile we'll touch in this batch.
    distinct_callers = list({cd.get("caller_number", "") for _, cd in cdr_dicts if cd.get("caller_number")})
    profile_obj_cache = preload_profiles(distinct_callers, operator_id=first_oid)
    for (_op, caller), prof in profile_obj_cache.items():
        profile_cache[caller] = prof.to_profile_dict()

    # Precompute # of distinct subscribers per tower — used to attach impacted_subscribers
    # to network/QoS alerts so operators see real-world incident scope at a glance.
    tower_subscribers: dict = defaultdict(set)
    for _, cd in cdr_dicts:
        tower = cd.get("cell_tower_id")
        caller = cd.get("caller_number")
        if tower and caller:
            tower_subscribers[tower].add(caller)
    tower_subscriber_count = {t: len(s) for t, s in tower_subscribers.items()}

    for start in range(0, total, MICRO_BATCH_SIZE):
        chunk = cdr_dicts[start:start + MICRO_BATCH_SIZE]
        all_results = []
        all_alerts = []

        for cdr_id, cdr_data in chunk:
            try:
                caller = cdr_data.get("caller_number", "")
                if caller and caller not in profile_cache:
                    p = get_profile_dict(caller, cdr_data.get("operator_id") or first_oid)
                    if p:
                        profile_cache[caller] = p

                profile = profile_cache.get(caller)
                results, alerts = _process_cdr_fast(
                    cdr_data, cdr_id, batch_id, use_threads,
                    profile=profile,
                    tower_subscriber_count=tower_subscriber_count,
                )
                all_results.extend(results)
                all_alerts.extend(alerts)
                processed += 1

                risk_scores = [ar.risk_score for ar in results if ar.status == "completed" and ar.risk_score]
                avg_risk = sum(risk_scores) / len(risk_scores) if risk_scores else 0
                was_flagged = len(alerts) > 0
                updated = update_profile(
                    cdr_data,
                    avg_risk=avg_risk,
                    was_flagged=was_flagged,
                    profile_obj_cache=profile_obj_cache,
                )
                if updated:
                    profile_cache[caller] = updated.to_profile_dict()

                if processed % sample_interval == 0:
                    for ar in results:
                        if ar.status == "completed":
                            socketio.emit("agent_event", {
                                "type": "agent_completed",
                                "agent_type": ar.agent_type,
                                "cdr_id": cdr_id,
                                "batch_id": batch_id,
                                "risk_score": ar.risk_score,
                                "findings_count": len(ar.findings) if ar.findings else 0,
                                "engine": ar.engine or "rule_based",
                                "fallback_reason": ar.fallback_reason,
                                "processing_time_ms": ar.processing_time_ms,
                                "timestamp": time.time(),
                            })
            except Exception as e:
                logger.exception("Failed processing CDR %d in batch %s", cdr_id, batch_id)
                errors += 1

        if all_results:
            db.session.add_all(all_results)
        if all_alerts:
            db.session.add_all(all_alerts)
        db.session.commit()

        batch_result_by_agent = {}
        for ar in all_results:
            if ar.status == "completed":
                batch_result_by_agent.setdefault(ar.cdr_id, {})[ar.agent_type] = ar

        tickets_created = 0
        actions_created = 0

        ticketable = [a for a in all_alerts if a.severity in ("critical", "high")]
        if ticketable:
            try:
                created_tickets = auto_create_tickets_bulk(ticketable)
                tickets_created = len(created_tickets)
            except Exception:
                logger.exception("Bulk ticket creation failed for batch %s", batch_id)

            for alert in ticketable:
                try:
                    notification_service.notify_alert(alert)
                except Exception:
                    logger.exception("Notification failed for alert %d", alert.id)

                try:
                    cdr_agents = batch_result_by_agent.get(alert.cdr_id, {})
                    ar = cdr_agents.get(alert.agent_type)
                    created = evaluate_actions(alert, agent_result=ar)
                    actions_created += len(created)
                except Exception:
                    logger.exception("Action evaluation failed for alert %d", alert.id)

        if all_alerts:
            socketio.emit("alert_event", {
                "type": "new_alerts_batch",
                "batch_id": batch_id,
                "count": len(all_alerts),
                "timestamp": time.time(),
            })

        if tickets_created > 0:
            socketio.emit("ticket_event", {
                "type": "tickets_batch",
                "batch_id": batch_id,
                "count": tickets_created,
                "timestamp": time.time(),
            })

        socketio.emit("batch_event", {
            "type": "batch_progress",
            "batch_id": batch_id,
            "processed": processed,
            "total": total,
            "errors": errors,
            "progress_pct": round(processed / total * 100, 1),
            "timestamp": time.time(),
        })

    try:
        _generate_network_metrics_from_cdrs(batch_id, cdr_dicts)
    except Exception:
        logger.exception("Failed generating network metrics for batch %s", batch_id)

    correlation_summary = {"correlations_found": 0}
    try:
        correlation_summary = _correlate_batch(batch_id)
        if correlation_summary.get("correlations_found", 0) > 0:
            socketio.emit("correlation_event", {
                "type": "correlations_completed",
                "batch_id": batch_id,
                "correlations_found": correlation_summary["correlations_found"],
                "rules_triggered": correlation_summary.get("rules_triggered", {}),
                "timestamp": time.time(),
            })
    except Exception:
        logger.exception("Correlation engine failed for batch %s", batch_id)

    timeseries_summary = {"total_findings": 0}
    try:
        timeseries_summary = run_timeseries_analysis(batch_id)
        if timeseries_summary.get("total_findings", 0) > 0:
            socketio.emit("timeseries_event", {
                "type": "timeseries_completed",
                "batch_id": batch_id,
                "total_findings": timeseries_summary["total_findings"],
                "tower_trends": timeseries_summary.get("tower_trends", {}),
                "fraud_spikes": timeseries_summary.get("fraud_spikes", {}),
                "revenue_trends": timeseries_summary.get("revenue_trends", {}),
                "timestamp": time.time(),
            })
    except Exception:
        logger.exception("Time-series analysis failed for batch %s", batch_id)

    velocity_summary = {"alerts_created": 0, "by_type": {}}
    try:
        velocity_summary = run_velocity_analysis(batch_id)
    except Exception:
        logger.exception("Fraud velocity analysis failed for batch %s", batch_id)

    # --- Post-batch churn scoring hook ---
    # Runs every N batches per operator in a daemon thread to keep ML scores fresh.
    # Any failure is swallowed so the batch pipeline always completes.
    import os as _os
    _churn_n = int(_os.environ.get("CHURN_SCORE_EVERY_N_BATCHES", _CHURN_SCORE_EVERY_N))
    if _churn_n > 0:
        _batch_counters[first_oid] = _batch_counters.get(first_oid, 0) + 1
        if _batch_counters[first_oid] % _churn_n == 0:
            _app = current_app._get_current_object()
            _oid_snap = first_oid

            def _churn_score_bg():
                try:
                    with _app.app_context():
                        from app.services.churn_scoring_service import score_all_subscribers
                        result = score_all_subscribers(_oid_snap)
                        logger.info("Post-batch churn scoring: %s", result)
                except Exception:
                    logger.exception("Post-batch churn scoring failed (operator=%s)", _oid_snap)

            import threading as _threading
            _threading.Thread(target=_churn_score_bg, daemon=True).start()

    # --- Post-batch findings aggregation ---
    # Runs synchronously so the batch_completed event carries the summary.
    # No LLM call here — AI analysis is triggered on-demand via /api/unified-analysis.
    unified_summary = {}
    try:
        from app.services.findings_aggregator import aggregate_batch_findings
        unified_summary = aggregate_batch_findings(batch_id)
        socketio.emit("unified_summary_event", {
            "type": "unified_summary_ready",
            "batch_id": batch_id,
            "summary": unified_summary,
            "timestamp": time.time(),
        })
    except Exception:
        logger.exception("Findings aggregation failed for batch %s", batch_id)

    socketio.emit("batch_event", {
        "type": "batch_completed",
        "batch_id": batch_id,
        "total": total,
        "processed": processed,
        "errors": errors,
        "correlations": correlation_summary.get("correlations_found", 0),
        "timeseries_findings": timeseries_summary.get("total_findings", 0),
        "velocity_findings": velocity_summary.get("alerts_created", 0),
        "unified_summary": unified_summary,
        "timestamp": time.time(),
    })

    return {
        "batch_id": batch_id,
        "total": total,
        "processed": processed,
        "errors": errors,
        "correlations": correlation_summary.get("correlations_found", 0),
        "timeseries_findings": timeseries_summary.get("total_findings", 0),
        "velocity_findings": velocity_summary.get("alerts_created", 0),
    }


def _generate_network_metrics_from_cdrs(batch_id, cdr_dicts):
    """Aggregate CDR records by tower + 10-min window to produce network metrics."""
    buckets = defaultdict(list)

    for _cdr_id, cdr in cdr_dicts:
        tower = cdr.get("cell_tower_id", "UNKNOWN")
        start_str = cdr.get("start_time")
        if not start_str:
            continue
        try:
            ts = datetime.fromisoformat(start_str) if isinstance(start_str, str) else start_str
        except (ValueError, TypeError):
            continue
        window = ts.replace(minute=(ts.minute // 10) * 10, second=0, microsecond=0)
        buckets[(tower, window)].append(cdr)

    if not buckets:
        return

    metrics = []
    for (tower, window), cdrs in buckets.items():
        n = len(cdrs)
        signals = [c.get("signal_strength", -70) for c in cdrs]
        qualities = [c.get("call_quality_score", 3.0) for c in cdrs]
        durations = [c.get("duration_seconds", 0) for c in cdrs]
        data_usages = [c.get("data_usage_mb", 0) for c in cdrs]

        dropped = sum(1 for c in cdrs if c.get("status") == "dropped")
        failed = sum(1 for c in cdrs if c.get("status") == "failed")
        completed = sum(1 for c in cdrs if c.get("status") == "completed")

        total_dur = sum(durations) or 1
        total_data = sum(data_usages)
        throughput = (total_data * 8) / total_dur if total_dur > 0 else 0

        oid = (cdrs[0].get("operator_id") or "default") if cdrs else "default"
        metrics.append(NetworkMetric(
            cell_tower_id=tower,
            timestamp=window,
            avg_signal_strength=round(sum(signals) / n, 1),
            dropped_call_rate=round((dropped + failed) / n, 4) if n else 0,
            avg_latency_ms=round(max(10, 100 - (sum(qualities) / n) * 15), 1),
            active_connections=n,
            data_throughput_mbps=round(throughput, 1),
            call_success_rate=round(completed / n, 4) if n else 0,
            avg_call_quality=round(sum(qualities) / n, 2),
            batch_id=batch_id,
            operator_id=oid,
        ))

    db.session.add_all(metrics)
    db.session.commit()
    logger.info("Generated %d network metrics for batch %s", len(metrics), batch_id)
