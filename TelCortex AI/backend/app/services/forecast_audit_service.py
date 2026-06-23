"""

forecast_audit_service  audit trail for Command Center predictive insights.



Exposes per-forecast lineage: id, generated time, source model, features,

confidence, and validation status.  Reads from the live command-center

snapshot plus persisted ML records (congestion forecasts) without altering

forecast calculation logic.

"""

from __future__ import annotations



import logging

import re

import threading

from datetime import datetime, timezone

from typing import Any, Optional



logger = logging.getLogger(__name__)

_LOG = "[ForecastAudit]"



_ML_SOURCES = frozenset({

    "XGBoost",

    "Prophet",

    "Ensemble (XGBoost + Prophet)",

    "Ensemble",

    "Rule Engine",

})



_INSIGHT_DOMAIN_MAP: dict[str, str] = {

    "ran_congestion":             "congestion",

    "latency_qos":                "tower_failure",

    "subscriber_dissatisfaction": "churn",

    "sla_financial":              "revenue_leakage",

    "escalation_velocity":        "fraud",

    "churn_acceleration":         "churn",

    "operations_backlog":         "tower_failure",

    "qos_trajectory":             "tower_failure",

}



_CONGESTION_MODEL_LABELS: dict[str, str] = {

    "xgboost":   "XGBoost",

    "prophet":   "Prophet",

    "ensemble":  "Ensemble (XGBoost + Prophet)",

}





def _is_ml_source(source: str | None) -> bool:

    s = (source or "").strip()

    if s in _ML_SOURCES:

        return True

    low = s.lower()

    return "xgboost" in low or "prophet" in low or "ensemble" in low





def _format_validation(pred: dict[str, Any] | None) -> dict[str, Any]:

    if not pred:

        return {

            "validated":        None,

            "confidence":       None,

            "validated_at":     None,

            "checks_passed":    0,

            "checks_failed":    0,

            "warnings":         [],

            "errors":           [],

            "status":           "not_applicable",

        }

    val = pred.get("validation") or {}

    checks = val.get("checks") or []

    passed = sum(1 for c in checks if c.get("passed"))

    failed = sum(1 for c in checks if not c.get("passed"))

    validated = val.get("validated")

    if validated is True:

        status = "passed"

    elif validated is False:

        status = "failed"

    else:

        status = "not_applicable"

    return {

        "validated":        validated,

        "confidence":       val.get("confidence"),

        "validated_at":     val.get("validated_at"),

        "checks_passed":    passed,

        "checks_failed":    failed,

        "warnings":         list(val.get("warnings") or []),

        "errors":           list(val.get("errors") or []),

        "status":           status,

    }





def _feature_row(

    name: str,

    value: Any = None,

    importance: Any = None,

    direction: str | None = None,

    feature_type: str = "model_feature",

) -> dict[str, Any]:

    row: dict[str, Any] = {"name": name, "type": feature_type}

    if value is not None:

        row["value"] = value

    if importance is not None:

        row["importance"] = importance

    if direction:

        row["direction"] = direction

    return row





def _features_from_prediction_details(pred: dict[str, Any]) -> list[dict[str, Any]]:

    details = pred.get("details") or {}

    features: list[dict[str, Any]] = []



    for reason in details.get("top_reasons") or []:

        if isinstance(reason, dict):

            features.append(_feature_row(

                name=str(reason.get("feature") or reason.get("name") or "unknown"),

                value=reason.get("value"),

                importance=reason.get("importance") or reason.get("shap_impact") or reason.get("impact"),

                direction=reason.get("direction"),

            ))

        elif isinstance(reason, str):

            features.append(_feature_row(name=reason, feature_type="driver"))



    snapshot = details.get("feature_snapshot")

    if isinstance(snapshot, dict):

        for key, val in snapshot.items():

            if not any(f.get("name") == key for f in features):

                features.append(_feature_row(name=key, value=val))



    scalar_keys = (

        "tower_id", "subscriber_id", "operator_id", "entity_id",

        "current_utilization", "predicted_utilization", "horizon_hours",

        "horizon_minutes", "retention_action",

    )

    for key in scalar_keys:

        if key in details and details[key] is not None:

            if not any(f.get("name") == key for f in features):

                features.append(_feature_row(name=key, value=details[key], feature_type="context"))



    return features[:25]





def _features_from_congestion_row(row: Any) -> list[dict[str, Any]]:

    features: list[dict[str, Any]] = []

    for drv in row.top_drivers or []:

        if isinstance(drv, dict):

            features.append(_feature_row(

                name=str(drv.get("feature") or "unknown"),

                value=drv.get("value"),

                importance=drv.get("importance"),

                direction=drv.get("direction"),

            ))

    snap = row.feature_snapshot

    if isinstance(snap, dict):

        for key, val in snap.items():

            if not any(f.get("name") == key for f in features):

                features.append(_feature_row(name=key, value=val))

    telemetry = (

        ("current_utilization", row.current_utilization),

        ("current_active_users", row.current_active_users),

        ("current_throughput_mbps", row.current_throughput_mbps),

        ("current_latency_ms", row.current_latency_ms),

        ("current_packet_loss_pct", row.current_packet_loss_pct),

    )

    for name, val in telemetry:

        if val is not None and not any(f.get("name") == name for f in features):

            features.append(_feature_row(name=name, value=val, feature_type="telemetry"))

    return features[:25]





def _features_from_heuristic(insight: dict[str, Any]) -> list[dict[str, Any]]:

    features: list[dict[str, Any]] = []

    for i, driver in enumerate(insight.get("drivers") or []):

        features.append(_feature_row(

            name=f"signal_{i + 1}",

            value=driver,

            feature_type="telemetry_signal",

        ))

    ptype = insight.get("prediction_type") or ""

    rule_inputs: dict[str, list[str]] = {

        "ran_congestion":             ["packet_loss_proxy", "attach_load_pattern", "cell_health"],

        "latency_qos":                ["latency_growth", "qos_monitor_rollup", "backhaul_delay"],

        "subscriber_dissatisfaction": ["drop_rate_composite", "qos_degradation", "peak_hour_demand"],

        "sla_financial":              ["packet_loss_slope", "non_compliant_towers", "sla_kpi_baseline"],

        "escalation_velocity":        ["alert_creation_rate", "unresolved_inventory", "noc_triage_load"],

        "churn_acceleration":         ["churn_velocity", "qos_churn_correlation", "cohort_exposure"],

        "operations_backlog":           ["open_tickets", "avg_risk_score", "queue_depth"],

        "qos_trajectory":             ["qos_agent_velocity", "ran_kpi_deterioration", "scheduler_saturation"],

    }

    for name in rule_inputs.get(ptype, []):

        if not any(f.get("name") == name for f in features):

            features.append(_feature_row(name=name, feature_type="rule_input"))

    return features[:25]





def _tower_id_from_insight(insight: dict[str, Any]) -> str | None:

    fid = str(insight.get("id") or "")

    m = re.match(r"cong-forecast-(.+)", fid)

    if m:

        return m.group(1)

    m = re.match(r"pred-cong-(.+)", fid)

    if m:

        return m.group(1)

    m = re.match(r"pred-lat-(.+)", fid)

    if m:

        return m.group(1)

    return None





def _load_congestion_forecast_row(tower_id: str, operator_id: str) -> Any | None:

    try:

        from app.models.congestion_models import TowerCongestionForecast

        return (

            TowerCongestionForecast.query

            .filter_by(tower_id=tower_id, operator_id=operator_id)

            .order_by(TowerCongestionForecast.forecasted_at.desc())

            .first()

        )

    except Exception:

        logger.exception("%s failed to load congestion forecast for %s", _LOG, tower_id)

        return None





class ForecastAuditService:

    """Builds audit records for Command Center predictive insights."""



    _instance: "ForecastAuditService | None" = None

    _lock = threading.Lock()



    @classmethod

    def get_instance(cls) -> "ForecastAuditService":

        if cls._instance is None:

            with cls._lock:

                if cls._instance is None:

                    cls._instance = cls()

        return cls._instance



    def build_audit_record(

        self,

        insight: dict[str, Any],

        domain_predictions: dict[str, Any],

        snapshot_generated_at: str,

        operator_id: str = "default",

    ) -> dict[str, Any]:

        ptype = insight.get("prediction_type") or ""

        domain = _INSIGHT_DOMAIN_MAP.get(ptype, "")

        pred = domain_predictions.get(domain) or {}

        meta = insight.get("forecast_metadata") or {}

        fid = str(insight.get("id") or "")



        origin = insight.get("forecast_origin") or "heuristic"

        wants_ml = origin == "ml" or fid.startswith("cong-forecast-")

        pred_source = pred.get("source") or ""

        is_ml = wants_ml and bool(pred) and _is_ml_source(pred_source)



        generated_at = (

            insight.get("generated_at")

            or (pred.get("timestamp") if is_ml else None)

            or snapshot_generated_at

        )



        tower_id = _tower_id_from_insight(insight)

        cong_row = (

            _load_congestion_forecast_row(tower_id, operator_id)

            if tower_id and fid.startswith("cong-forecast-")

            else None

        )



        if cong_row:

            source_model = _CONGESTION_MODEL_LABELS.get(

                (cong_row.model_type or "").lower(),

                cong_row.model_type or "XGBoost",

            )

            model_version = cong_row.model_version or pred.get("model_version") or "N/A"

            generated_at = (

                cong_row.forecasted_at.isoformat() + "Z"

                if cong_row.forecasted_at else generated_at

            )

            confidence = int(round((cong_row.confidence_score or 0) * 100))

            features_used = _features_from_congestion_row(cong_row)

            is_ml = True

        elif is_ml:

            source_model = pred_source or meta.get("forecast_methodology") or "XGBoost"

            model_version = pred.get("model_version") or "N/A"

            confidence = int(

                (pred.get("validation") or {}).get("confidence")

                or pred.get("confidence")

                or meta.get("confidence_pct")

                or round((insight.get("confidence") or 0) * 100)

            )

            features_used = _features_from_prediction_details(pred)

            if not features_used:

                features_used = [

                    _feature_row(name=d, feature_type="driver")

                    for d in (insight.get("drivers") or [])[:5]

                ]

        else:

            source_model = "Telemetry Rule Engine"

            model_version = "escalation_v1"

            confidence = int(

                meta.get("confidence_pct")

                or round((insight.get("confidence") or 0) * 100)

            )

            features_used = _features_from_heuristic(insight)



        validation_status = _format_validation(pred if is_ml else None)



        return {

            "forecast_id":          fid,

            "generated_at":         generated_at,

            "source_model":         source_model,

            "model_version":        model_version,

            "prediction_source":    meta.get("prediction_source") or (

                "prediction_service" if is_ml else "Telemetry Escalation Engine"

            ),

            "features_used":        features_used,

            "confidence":           confidence,

            "validation_status":    validation_status,

            "probability_pct":      insight.get("probability_pct"),

            "prediction_type":      ptype,

            "domain":               domain,

            "forecast_origin":      origin,

            "is_ml":                is_ml,

            "horizon_minutes":      insight.get("horizon_minutes"),

            "severity":             insight.get("severity"),

            "message":              insight.get("message"),

            "drivers":              list(insight.get("drivers") or []),

            "entity": {

                "tower_id":      tower_id,

                "subscriber_id": (pred.get("details") or {}).get("subscriber_id"),

            },

        }



    def build_audit_trail(

        self,

        operator_id: str = "default",

        snapshot: dict[str, Any] | None = None,

    ) -> list[dict[str, Any]]:

        if snapshot is None:

            from app.services.command_center_service import build_command_center_snapshot

            snapshot = build_command_center_snapshot(operator_id)



        insights = snapshot.get("predictive_insights") or []

        domain_predictions = snapshot.get("domain_predictions") or {}

        generated_at = snapshot.get("generated_at") or datetime.now(timezone.utc).isoformat()



        return [

            self.build_audit_record(ins, domain_predictions, generated_at, operator_id)

            for ins in insights

        ]



    def get_forecast_audit(

        self,

        forecast_id: str,

        operator_id: str = "default",

        snapshot: dict[str, Any] | None = None,

    ) -> dict[str, Any] | None:

        trail = self.build_audit_trail(operator_id, snapshot)

        for record in trail:

            if record.get("forecast_id") == forecast_id:

                return record

        return None





def get_forecast_audit_service() -> ForecastAuditService:

    return ForecastAuditService.get_instance()

