import logging
from datetime import datetime
from app.extensions import db
from app.models.agent_config import AgentConfig

logger = logging.getLogger(__name__)

AGENT_DEFAULTS = {
    "fraud_detection": {
        "PREMIUM_PREFIXES": ["+900", "+976", "+809", "+284", "+649"],
        "DURATION_ANOMALY_THRESHOLD": 7200,
        "LOW_BILLING_RATIO_THRESHOLD": 0.005,
        "RAPID_CALL_DURATION_THRESHOLD": 15,
        "WEAK_SIGNAL_THRESHOLD": -95,
    },
    "network_anomaly": {
        "SIGNAL_CRITICAL": -100,
        "SIGNAL_WARNING": -90,
        "QUALITY_CRITICAL": 1.5,
        "QUALITY_WARNING": 2.5,
        "LATENCY_WARNING": 80,
        "DROP_RATE_WARNING": 0.08,
    },
    "revenue_leakage": {
        "VOICE_RATE_PER_SEC": 0.015,
        "DATA_RATE_PER_MB": 0.008,
        "SMS_RATE": 0.10,
        "INTL_MULTIPLIER": 3.5,
        "ZERO_BILLING_THRESHOLD": 0.01,
        "UNDERBILLING_RATIO": 0.5,
    },
    "qos_monitor": {
        "QUALITY_EXCELLENT": 4.0,
        "QUALITY_GOOD": 3.0,
        "QUALITY_FAIR": 2.0,
        "SIGNAL_GOOD": -70,
        "SIGNAL_FAIR": -85,
        "SLA_QUALITY_TARGET": 3.5,
        "SLA_DROP_RATE_MAX": 0.05,
    },
    "churn_prediction": {
        "QUALITY_DROP_THRESHOLD": 1.0,
        "DROP_RATIO_SPIKE": 0.05,
        "USAGE_DECLINE_RATIO": 0.4,
        "ZERO_BILLING_THRESHOLD": 0.01,
        "WEAK_SIGNAL_THRESHOLD": -90,
    },
}

THRESHOLD_META = {
    "fraud_detection": {
        "PREMIUM_PREFIXES": {"label": "Premium Rate Prefixes", "type": "list", "description": "Phone prefixes flagged as premium rate"},
        "DURATION_ANOMALY_THRESHOLD": {"label": "Duration Anomaly (sec)", "type": "number", "description": "Calls longer than this are anomalous"},
        "LOW_BILLING_RATIO_THRESHOLD": {"label": "Low Billing Ratio", "type": "number", "description": "Min billing per second for intl calls"},
        "RAPID_CALL_DURATION_THRESHOLD": {"label": "Rapid Call Duration (sec)", "type": "number", "description": "Calls shorter than this flagged as robocalls"},
        "WEAK_SIGNAL_THRESHOLD": {"label": "Weak Signal (dBm)", "type": "number", "description": "Signal below this flags SIM box risk"},
    },
    "network_anomaly": {
        "SIGNAL_CRITICAL": {"label": "Signal Critical (dBm)", "type": "number", "description": "Signal below this is critical"},
        "SIGNAL_WARNING": {"label": "Signal Warning (dBm)", "type": "number", "description": "Signal below this triggers warning"},
        "QUALITY_CRITICAL": {"label": "Quality Critical", "type": "number", "description": "Quality below this is critical (0-5)"},
        "QUALITY_WARNING": {"label": "Quality Warning", "type": "number", "description": "Quality below this triggers warning (0-5)"},
        "LATENCY_WARNING": {"label": "Latency Warning (ms)", "type": "number", "description": "Latency above this triggers warning"},
        "DROP_RATE_WARNING": {"label": "Drop Rate Warning", "type": "number", "description": "Drop rate above this triggers warning (0-1)"},
    },
    "revenue_leakage": {
        "VOICE_RATE_PER_SEC": {"label": "Voice Rate ($/sec)", "type": "number", "description": "Expected voice rate per second"},
        "DATA_RATE_PER_MB": {"label": "Data Rate ($/MB)", "type": "number", "description": "Expected data rate per MB"},
        "SMS_RATE": {"label": "SMS Rate ($)", "type": "number", "description": "Expected SMS rate"},
        "INTL_MULTIPLIER": {"label": "International Multiplier", "type": "number", "description": "Rate multiplier for international calls"},
        "ZERO_BILLING_THRESHOLD": {"label": "Zero Billing Threshold ($)", "type": "number", "description": "Below this is considered zero-billed"},
        "UNDERBILLING_RATIO": {"label": "Underbilling Ratio", "type": "number", "description": "Billing below this ratio of expected flags underbilling"},
    },
    "qos_monitor": {
        "QUALITY_EXCELLENT": {"label": "Quality Excellent", "type": "number", "description": "Above this = excellent quality (0-5)"},
        "QUALITY_GOOD": {"label": "Quality Good", "type": "number", "description": "Above this = good quality (0-5)"},
        "QUALITY_FAIR": {"label": "Quality Fair", "type": "number", "description": "Above this = fair quality (0-5)"},
        "SIGNAL_GOOD": {"label": "Signal Good (dBm)", "type": "number", "description": "Above this = good signal"},
        "SIGNAL_FAIR": {"label": "Signal Fair (dBm)", "type": "number", "description": "Above this = fair signal"},
        "SLA_QUALITY_TARGET": {"label": "SLA Quality Target", "type": "number", "description": "Minimum quality for SLA compliance"},
        "SLA_DROP_RATE_MAX": {"label": "SLA Max Drop Rate", "type": "number", "description": "Maximum acceptable drop rate (0-1)"},
    },
    "churn_prediction": {
        "QUALITY_DROP_THRESHOLD": {"label": "Quality Drop Threshold", "type": "number", "description": "Quality drop from baseline that triggers risk"},
        "DROP_RATIO_SPIKE": {"label": "Drop Ratio Spike", "type": "number", "description": "Drop rate increase that triggers risk"},
        "USAGE_DECLINE_RATIO": {"label": "Usage Decline Ratio", "type": "number", "description": "Usage decrease ratio that triggers risk"},
        "ZERO_BILLING_THRESHOLD": {"label": "Zero Billing Threshold ($)", "type": "number", "description": "Below this is considered zero-billed"},
        "WEAK_SIGNAL_THRESHOLD": {"label": "Weak Signal (dBm)", "type": "number", "description": "Signal below this increases churn risk"},
    },
}


_CONFIG_CACHE: dict[str, dict] = {}


def _invalidate_config_cache(agent_type: str | None = None) -> None:
    """Drop cached thresholds. Call after any config mutation."""
    global _CONFIG_CACHE
    if agent_type is None:
        _CONFIG_CACHE = {}
    else:
        # Invalidate all cache entries for this agent_type across all operators
        keys_to_drop = [k for k in _CONFIG_CACHE if k.endswith(f":{agent_type}")]
        for k in keys_to_drop:
            del _CONFIG_CACHE[k]
        _CONFIG_CACHE.pop(agent_type, None)


def get_config(agent_type: str, operator_id: str = "default") -> dict:
    """Return thresholds for an agent, optionally applying per-operator overrides.

    Cache key is "<operator_id>:<agent_type>" so different operators get isolated
    config objects. Falls back to code defaults if no DB config exists.
    """
    cache_key = f"{operator_id}:{agent_type}"
    cached = _CONFIG_CACHE.get(cache_key)
    if cached is not None:
        return cached

    cfg = AgentConfig.query.filter_by(agent_type=agent_type).first()
    if cfg and cfg.thresholds:
        merged = dict(AGENT_DEFAULTS.get(agent_type, {}))
        merged.update(cfg.thresholds)
        result = merged
    else:
        result = dict(AGENT_DEFAULTS.get(agent_type, {}))

    # Apply per-operator threshold overrides from the Operator model
    if operator_id and operator_id != "default":
        try:
            from app.models.operator import Operator
            op = Operator.query.get(operator_id)
            if op and op.threshold_overrides:
                overrides = op.threshold_overrides.get(agent_type, {})
                if overrides:
                    result = {**result, **overrides}
        except Exception:
            pass  # Silently skip if Operator table not yet available

    _CONFIG_CACHE[cache_key] = result
    return result


def get_config_record(agent_type: str) -> AgentConfig | None:
    return AgentConfig.query.filter_by(agent_type=agent_type).first()


def get_all_configs() -> list[dict]:
    configs = AgentConfig.query.order_by(AgentConfig.agent_type).all()
    result = []
    for cfg in configs:
        d = cfg.to_dict()
        d["defaults"] = AGENT_DEFAULTS.get(cfg.agent_type, {})
        d["meta"] = THRESHOLD_META.get(cfg.agent_type, {})
        result.append(d)
    return result


def update_config(agent_type: str, thresholds: dict, username: str = "admin") -> AgentConfig:
    cfg = AgentConfig.query.filter_by(agent_type=agent_type).first()
    if not cfg:
        cfg = AgentConfig(agent_type=agent_type, thresholds=thresholds)
        db.session.add(cfg)
    else:
        cfg.thresholds = thresholds
    cfg.updated_at = datetime.utcnow()
    cfg.updated_by = username
    db.session.commit()
    _invalidate_config_cache(agent_type)
    logger.info("Updated config for %s by %s", agent_type, username)
    return cfg


def toggle_agent(agent_type: str, enabled: bool, username: str = "admin") -> AgentConfig:
    cfg = AgentConfig.query.filter_by(agent_type=agent_type).first()
    if cfg:
        cfg.is_enabled = enabled
        cfg.updated_at = datetime.utcnow()
        cfg.updated_by = username
        db.session.commit()
        _invalidate_config_cache(agent_type)
    return cfg


def reset_defaults() -> list[dict]:
    """Reset all agent configs to code defaults."""
    for agent_type, defaults in AGENT_DEFAULTS.items():
        cfg = AgentConfig.query.filter_by(agent_type=agent_type).first()
        if cfg:
            cfg.thresholds = dict(defaults)
            cfg.is_enabled = True
            cfg.updated_at = datetime.utcnow()
            cfg.updated_by = "system"
    db.session.commit()
    _invalidate_config_cache()
    logger.info("All agent configs reset to defaults")
    return get_all_configs()


def seed_defaults():
    """Create configs from code defaults if they don't exist yet."""
    existing = {c.agent_type for c in AgentConfig.query.all()}
    created = 0
    for agent_type, defaults in AGENT_DEFAULTS.items():
        if agent_type not in existing:
            cfg = AgentConfig(
                agent_type=agent_type,
                thresholds=dict(defaults),
                is_enabled=True,
                updated_by="system",
            )
            db.session.add(cfg)
            created += 1
    if created:
        db.session.commit()
        _invalidate_config_cache()
        logger.info("Seeded %d agent configs", created)
