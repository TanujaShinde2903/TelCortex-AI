"""
churn_intelligence_service - AI-powered churn narrative layer (Ollama / Qwen3:8B).

Builds on top of the existing churn ML pipeline:
    * churn_outlook_service.get_churn_outlook()      -> aggregate KPIs + drivers
    * churn_outlook_service.get_high_risk_customers() -> per-customer detail

It sends the aggregate findings to the configured LLM (Ollama by default) and
asks for a strict-JSON executive narrative.  If the LLM is unavailable or
returns malformed JSON, a deterministic rule-based narrative is produced so the
dashboard always has populated content.

Public API:
    get_churn_intelligence(operator_id, force_refresh=False) -> dict
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

# In-memory cache: key -> (payload, expires_at).  Keeps the slow LLM call from
# running on every dashboard refresh.
_cache: dict[str, tuple[dict, float]] = {}
_CACHE_TTL_SECONDS = 600  # 10 minutes

# Tracks cache keys whose LLM narrative is being generated in a background
# thread, so we don't spawn duplicate generations for the same findings.
_generating: set[str] = set()
_gen_lock = threading.Lock()

# Fraction of at-risk revenue that proactive retention typically recovers.
_RETENTION_RECOVERY_RATE = 0.35

# Feature -> human-readable churn reason.
_FEATURE_LABELS: dict[str, str] = {
    "dropped_call_ratio":       "High dropped-call rate",
    "call_drop_trend_7d":       "Worsening dropped-call trend",
    "recent_qos_risk_avg_7d":   "Declining quality of service",
    "avg_quality_score":        "Low call quality",
    "quality_trend_slope":      "Deteriorating call quality",
    "signal_trend_slope":       "Weakening signal strength",
    "avg_signal_strength":      "Poor signal coverage",
    "usage_trend_30d":          "Falling usage activity",
    "data_usage_trend_30d":     "Declining data usage",
    "complaint_count_30d":      "Rising customer complaints",
    "recent_churn_risk_avg_7d": "Elevated recent churn signals",
    "recharge_delay_days":      "Delayed recharges",
    "arpu":                     "Low average revenue per user",
    "days_since_last_activity": "Long inactivity",
    "anomaly_count":            "Network anomalies on account",
    "international_call_ratio": "International calling pattern shift",
    "total_sms":                "Low SMS engagement",
    "total_calls":              "Declining call volume",
    "avg_billing_amount":       "Billing pattern change",
    "account_age_days":         "Account tenure risk",
}

# Retention action code -> readable label.
_ACTION_LABELS: dict[str, str] = {
    "offer_discount":      "Offer targeted discount",
    "priority_support":    "Assign priority support",
    "loyalty_bonus":       "Grant loyalty bonus",
    "network_improvement": "Prioritise network improvement",
    "plan_upgrade":        "Recommend plan upgrade",
    "monitor":             "Monitor closely",
}


def humanise_feature(feature: str) -> str:
    """Map a raw model feature name to a human-readable churn reason."""
    if not feature:
        return "General risk factors"
    return _FEATURE_LABELS.get(
        feature,
        feature.replace("_", " ").strip().capitalize(),
    )


def humanise_action(action: Optional[str]) -> str:
    """Map a retention action code to a readable label."""
    if not action:
        return "Monitor closely"
    return _ACTION_LABELS.get(action, action.replace("_", " ").strip().capitalize())


# --------------------------------------------------------------------------- #
# Public entry point                                                          #
# --------------------------------------------------------------------------- #

def get_churn_intelligence(
    operator_id: str = "default",
    force_refresh: bool = False,
    wait_for_ai: bool = False,
) -> dict[str, Any]:
    """
    Aggregate churn findings and generate an AI executive narrative.

    The deterministic metrics are always computed synchronously and returned
    immediately.  The LLM narrative (Ollama / Qwen3:8B) is slow on CPU, so by
    default it is generated in a background thread and cached: the first call
    returns a fast rule-based narrative tagged status="generating", and a
    subsequent call returns the cached LLM narrative.  Pass wait_for_ai=True to
    block until the LLM narrative is ready.

    Returns a dict combining deterministic metrics with the LLM narrative:
        total_customers, predicted_churners, expected_churners_30d,
        revenue_at_risk, revenue_at_risk_formatted, estimated_revenue_saved,
        churn_distribution, top_churn_drivers, high_risk_customers, ai{...}
    """
    from app.services.churn_outlook_service import (
        get_churn_outlook,
        get_high_risk_customers,
    )

    outlook = get_churn_outlook(operator_id)
    customers_raw = get_high_risk_customers(operator_id, limit=100)
    distribution = _risk_distribution(operator_id)

    total_customers = outlook.get("total_subscribers", 0)
    predicted_churners = outlook.get("high_risk_subscribers", 0)
    revenue_at_risk = float(outlook.get("revenue_at_risk", 0.0) or 0.0)
    top_drivers = outlook.get("top_churn_drivers", []) or []

    # Decorate drivers with readable labels.
    drivers = [
        {
            "feature": d.get("feature", ""),
            "label": humanise_feature(d.get("feature", "")),
            "impact_pct": d.get("impact_pct", 0),
        }
        for d in top_drivers
    ]

    high_risk_customers = _build_customer_rows(customers_raw)
    estimated_revenue_saved = round(revenue_at_risk * _RETENTION_RECOVERY_RATE, 2)

    findings = {
        "total_customers": total_customers,
        "predicted_churners": predicted_churners,
        "expected_churners_30d": outlook.get("expected_churners_30d", 0.0),
        "revenue_at_risk": revenue_at_risk,
        "churn_distribution": distribution,
        "top_churn_drivers": drivers,
        "recommended_focus": outlook.get("recommended_focus", ""),
        "sample_customers": high_risk_customers[:10],
    }

    # Empty dataset: skip the LLM call entirely.
    if total_customers == 0:
        ai = _empty_ai_narrative()
    else:
        cache_key = _cache_key(operator_id, findings)
        cached = None if force_refresh else _cache_get(cache_key)

        if cached is not None:
            logger.info("[CHURN_AI] cache hit operator=%s", operator_id)
            ai = cached
        elif wait_for_ai:
            ai = _generate_ai_narrative(findings)
            _cache_set(cache_key, ai)
        else:
            # Return a fast rule-based narrative now; generate the LLM
            # narrative in the background and cache it for the next refresh.
            ai = _rule_based_narrative(findings)
            ai["engine"] = "rule_based"
            ai["status"] = "generating"
            _start_background_generation(operator_id, findings, cache_key)

    return {
        "operator_id": operator_id,
        "total_customers": total_customers,
        "predicted_churners": predicted_churners,
        "expected_churners_30d": outlook.get("expected_churners_30d", 0.0),
        "revenue_at_risk": revenue_at_risk,
        "revenue_at_risk_formatted": _format_currency(revenue_at_risk),
        "estimated_revenue_saved": estimated_revenue_saved,
        "estimated_revenue_saved_formatted": _format_currency(estimated_revenue_saved),
        "churn_distribution": distribution,
        "top_churn_drivers": drivers,
        "recommended_focus": outlook.get("recommended_focus", ""),
        "high_risk_customers": high_risk_customers,
        "ai": ai,
    }


# --------------------------------------------------------------------------- #
# LLM narrative                                                               #
# --------------------------------------------------------------------------- #

_SYSTEM_PROMPT = "You are a telecom customer-retention expert."


def _build_user_prompt(findings: dict) -> str:
    drivers_text = "\n".join(
        f"  - {d['label']} ({d['impact_pct']}% of risk)"
        for d in findings["top_churn_drivers"]
    ) or "  - No dominant drivers identified"

    customers_text = "\n".join(
        f"  - {c['customer_id']}: risk {c['risk_score']}/100, "
        f"reason: {c['primary_reason']}"
        for c in findings["sample_customers"]
    ) or "  - None"

    dist = findings["churn_distribution"]

    return (
        "Analyze the following telecom churn findings and produce an executive "
        "retention briefing.\n\n"
        f"=== CHURN FINDINGS ===\n"
        f"Total customers analysed : {findings['total_customers']}\n"
        f"Predicted churners (high/critical risk): {findings['predicted_churners']}\n"
        f"Expected churners (30d, probability sum): {findings['expected_churners_30d']}\n"
        f"Revenue at risk          : {_format_currency(findings['revenue_at_risk'])}\n"
        f"Risk distribution        : critical={dist.get('critical', 0)}, "
        f"high={dist.get('high', 0)}, medium={dist.get('medium', 0)}, "
        f"low={dist.get('low', 0)}\n"
        f"Recommended focus area   : {findings['recommended_focus']}\n\n"
        f"=== TOP CHURN DRIVERS ===\n{drivers_text}\n\n"
        f"=== SAMPLE HIGH-RISK CUSTOMERS ===\n{customers_text}\n\n"
        "Return ONLY a valid JSON object with EXACTLY these keys and no extra "
        "text:\n"
        "{\n"
        '  "executive_summary": "2-3 sentence summary for leadership",\n'
        '  "customers_at_risk": 0,\n'
        '  "top_churn_reasons": ["reason 1", "reason 2", "reason 3"],\n'
        '  "revenue_at_risk": "human-readable amount",\n'
        '  "recommended_actions": ["action 1", "action 2", "action 3"],\n'
        '  "retention_strategy": "1-2 sentence overarching strategy"\n'
        "}"
    )


def _start_background_generation(
    operator_id: str, findings: dict, cache_key: str
) -> None:
    """
    Generate the LLM narrative in a daemon thread and cache the result, so the
    HTTP request can return immediately with a rule-based placeholder.
    """
    from flask import current_app

    with _gen_lock:
        if cache_key in _generating:
            return  # already in progress
        _generating.add(cache_key)

    app = current_app._get_current_object()

    def _run() -> None:
        try:
            with app.app_context():
                ai = _generate_ai_narrative(findings)
                ai["status"] = "ready"
                _cache_set(cache_key, ai)
                logger.info(
                    "[CHURN_AI] background narrative cached operator=%s engine=%s",
                    operator_id, ai.get("engine"),
                )
        except Exception:
            logger.exception(
                "[CHURN_AI] background generation failed operator=%s", operator_id
            )
        finally:
            with _gen_lock:
                _generating.discard(cache_key)

    threading.Thread(
        target=_run, name=f"churn-ai-{cache_key[:8]}", daemon=True
    ).start()
    logger.info("[CHURN_AI] background generation started operator=%s", operator_id)


def _generate_ai_narrative(findings: dict) -> dict:
    """Call the configured LLM provider and parse its JSON narrative."""
    from flask import current_app
    from app.services.llm.provider_factory import get_llm_provider

    user_prompt = _build_user_prompt(findings)
    t0 = time.perf_counter()

    try:
        provider = get_llm_provider(dict(current_app.config))
        raw = provider.generate(_SYSTEM_PROMPT, user_prompt)
        parsed = _parse_json(raw)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        narrative = _normalise_ai(parsed, findings)
        narrative["engine"] = provider.name()
        narrative["model"] = getattr(provider, "model", lambda: "")() or ""
        narrative["latency_ms"] = elapsed_ms
        logger.info(
            "[CHURN_AI] narrative generated engine=%s latency_ms=%d",
            narrative["engine"], elapsed_ms,
        )
        return narrative

    except Exception as exc:
        logger.warning("[CHURN_AI] LLM narrative failed (%s) - using fallback", exc)
        fallback = _rule_based_narrative(findings)
        fallback["engine"] = "rule_based_fallback"
        fallback["fallback_reason"] = str(exc)
        return fallback


def _normalise_ai(parsed: dict, findings: dict) -> dict:
    """Coerce LLM output into the expected schema with safe defaults."""
    def _as_list(val) -> list[str]:
        if isinstance(val, list):
            return [str(x) for x in val if str(x).strip()]
        if isinstance(val, str) and val.strip():
            return [val.strip()]
        return []

    customers_at_risk = parsed.get("customers_at_risk")
    if not isinstance(customers_at_risk, int):
        customers_at_risk = findings["predicted_churners"]

    return {
        "executive_summary": str(
            parsed.get("executive_summary")
            or "Churn analysis complete."
        ).strip(),
        "customers_at_risk": customers_at_risk,
        "top_churn_reasons": _as_list(parsed.get("top_churn_reasons"))
        or [d["label"] for d in findings["top_churn_drivers"][:3]],
        "revenue_at_risk": str(
            parsed.get("revenue_at_risk")
            or _format_currency(findings["revenue_at_risk"])
        ).strip(),
        "recommended_actions": _as_list(parsed.get("recommended_actions"))
        or _default_actions(findings),
        "retention_strategy": str(
            parsed.get("retention_strategy")
            or "Prioritise proactive outreach to high-risk customers."
        ).strip(),
    }


def _rule_based_narrative(findings: dict) -> dict:
    """Deterministic narrative used when the LLM is unavailable."""
    total = findings["total_customers"]
    churners = findings["predicted_churners"]
    reasons = [d["label"] for d in findings["top_churn_drivers"][:3]]
    rev = findings["revenue_at_risk"]

    pct = round(100.0 * churners / total, 1) if total else 0.0
    summary = (
        f"{churners} of {total} analysed customers ({pct}%) are at high churn "
        f"risk, placing {_format_currency(rev)} of monthly revenue at risk. "
    )
    if reasons:
        summary += f"The leading driver is {reasons[0].lower()}."

    return {
        "executive_summary": summary,
        "customers_at_risk": churners,
        "top_churn_reasons": reasons or ["Insufficient signal to rank drivers"],
        "revenue_at_risk": _format_currency(rev),
        "recommended_actions": _default_actions(findings),
        "retention_strategy": (
            "Focus retention spend on the high-risk cohort, addressing "
            f"{(findings.get('recommended_focus') or 'network quality').lower()} first."
        ),
    }


def _default_actions(findings: dict) -> list[str]:
    """Build retention actions from observed customer-level actions + drivers."""
    actions: list[str] = []
    seen: set[str] = set()
    for c in findings["sample_customers"]:
        act = c.get("recommended_action")
        if act and act not in seen:
            seen.add(act)
            actions.append(act)
        if len(actions) >= 3:
            break
    if not actions:
        focus = findings.get("recommended_focus") or "Network Quality"
        actions = [
            f"Launch a {focus.lower()} improvement programme",
            "Offer targeted retention incentives to high-risk customers",
            "Set up proactive support outreach for at-risk accounts",
        ]
    return actions


def _empty_ai_narrative() -> dict:
    return {
        "executive_summary": (
            "No scored customers yet. Upload a CDR dataset or generate demo "
            "data, then retrain the churn model to populate this report."
        ),
        "customers_at_risk": 0,
        "top_churn_reasons": [],
        "revenue_at_risk": _format_currency(0),
        "recommended_actions": [],
        "retention_strategy": "",
        "engine": "none",
    }


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #

def _build_customer_rows(customers_raw: list[dict]) -> list[dict]:
    """Transform outlook customer rows into dashboard table rows."""
    rows = []
    for c in customers_raw:
        prob = float(c.get("churn_probability") or 0.0)
        driver = c.get("top_shap_driver") or {}
        reason = humanise_feature(driver.get("feature", "")) if driver else "General risk"
        rows.append({
            "customer_id": c.get("subscriber_id", ""),
            "risk_score": round(prob * 100),
            "churn_probability": round(prob, 4),
            "risk_tier": c.get("risk_tier", ""),
            "primary_reason": reason,
            "recommended_action": humanise_action(c.get("retention_action")),
        })
    return rows


def _risk_distribution(operator_id: str) -> dict[str, int]:
    """Count scored subscribers by risk tier."""
    from app.models.churn_ml_models import SubscriberChurnScore
    from sqlalchemy import func

    dist = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    try:
        rows = (
            SubscriberChurnScore.query
            .filter_by(operator_id=operator_id)
            .with_entities(
                SubscriberChurnScore.risk_tier,
                func.count().label("cnt"),
            )
            .group_by(SubscriberChurnScore.risk_tier)
            .all()
        )
        for tier, cnt in rows:
            key = (tier or "low").lower()
            if key in dist:
                dist[key] = int(cnt)
    except Exception:
        logger.exception("[CHURN_AI] risk distribution query failed")
    return dist


def _format_currency(amount: float) -> str:
    """Format an INR amount compactly (e.g. Rs 1.6L, Rs 51.8K)."""
    amount = float(amount or 0.0)
    if amount >= 1e7:
        return f"Rs {amount / 1e7:.1f}Cr"
    if amount >= 1e5:
        return f"Rs {amount / 1e5:.1f}L"
    if amount >= 1e3:
        return f"Rs {amount / 1e3:.1f}K"
    return f"Rs {amount:,.0f}"


def _parse_json(raw: str) -> dict:
    """Parse a JSON object from raw LLM text, tolerating trailing prose."""
    raw = (raw or "").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(raw[start:end + 1])
    raise ValueError("No JSON object found in LLM response")


def _cache_key(operator_id: str, findings: dict) -> str:
    payload = json.dumps(
        {
            "op": operator_id,
            "total": findings["total_customers"],
            "churners": findings["predicted_churners"],
            "rev": round(findings["revenue_at_risk"], 0),
            "drivers": [d["feature"] for d in findings["top_churn_drivers"]],
        },
        sort_keys=True,
    )
    return hashlib.md5(payload.encode()).hexdigest()


def _cache_get(key: str) -> Optional[dict]:
    entry = _cache.get(key)
    if entry and time.time() < entry[1]:
        return entry[0]
    return None


def _cache_set(key: str, value: dict) -> None:
    _cache[key] = (value, time.time() + _CACHE_TTL_SECONDS)
    expired = [k for k, (_, exp) in _cache.items() if time.time() > exp]
    for k in expired:
        _cache.pop(k, None)
