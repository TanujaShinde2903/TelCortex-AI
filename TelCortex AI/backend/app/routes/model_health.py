# -*- coding: utf-8 -*-
"""
model_health routes    /api/model-health/*

Endpoints
---------
GET  /api/model-health/
     Return the active health record for all five domains + a summary.

GET  /api/model-health/<domain>
     Return the active health record for one domain + its version history.

POST /api/model-health/sync
     Re-run auto_populate() to sync the model_metrics (churn) table and
     ensure rule-engine stubs for non-ML domains.

GET  /api/model-health/status
     Quick health-check endpoint (no DB required).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

logger = logging.getLogger(__name__)

model_health_bp = Blueprint("model_health", __name__)

_VALID_DOMAINS = frozenset(
    ("churn", "fraud", "congestion", "revenue_leakage", "tower_failure")
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(data: dict | list, **extra) -> tuple:
    return jsonify({"status": "ok", "generated_at": datetime.now(timezone.utc).isoformat(), **extra, "data": data}), 200


def _err(msg: str, code: int = 400) -> tuple:
    return jsonify({"status": "error", "message": msg}), code


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@model_health_bp.route("/", methods=["GET"])
def all_health():
    """
    Return active health records for all five prediction domains.

    Response shape
    --------------
    {
      "status":       "ok",
      "generated_at": "...",
      "summary": {
        "total_domains":    5,
        "ml_models_active": 1,
        "rule_engines":     4,
        "healthy":          1,   // grade = "good"
        "degraded":         0,   // grade = "fair"
        "at_risk":          0,   // grade = "poor"
      },
      "data": {
        "churn":           { ...ModelHealth.to_dict() },
        "fraud":           { ... },
        "congestion":      { ... },
        "revenue_leakage": { ... },
        "tower_failure":   { ... },
      }
    }
    """
    try:
        from app.services.model_health_service import get_model_health_service

        svc = get_model_health_service()
        health = svc.get_all_health()

        grades = [v.get("health_grade", "no_ml") for v in health.values()]
        ml_active = sum(1 for v in health.values() if v.get("algorithm", "rule_engine") != "rule_engine")

        summary = {
            "total_domains":    len(health),
            "ml_models_active": ml_active,
            "rule_engines":     len(health) - ml_active,
            "healthy":          grades.count("good"),
            "degraded":         grades.count("fair"),
            "at_risk":          grades.count("poor"),
            "no_ml":            grades.count("no_ml"),
        }

        return _ok(health, summary=summary)

    except Exception as exc:
        logger.exception("[model_health] all_health error")
        return _err(str(exc), 500)


@model_health_bp.route("/<domain>", methods=["GET"])
def domain_health(domain: str):
    """
    Return the active health record + version history for one domain.

    Query params:
      history=true    include version history list (default: false)
    """
    if domain not in _VALID_DOMAINS:
        return _err(f"Unknown domain '{domain}'. Valid: {', '.join(sorted(_VALID_DOMAINS))}")

    try:
        from app.services.model_health_service import get_model_health_service

        svc   = get_model_health_service()
        active = svc.get_domain_health(domain)

        payload: dict = {"active": active}

        if request.args.get("history", "false").lower() == "true":
            payload["history"] = svc.list_versions(domain)

        return _ok(payload)

    except Exception as exc:
        logger.exception("[model_health] domain_health error domain=%s", domain)
        return _err(str(exc), 500)


@model_health_bp.route("/sync", methods=["POST"])
def sync():
    """
    Re-sync model_health from existing churn model_metrics table and
    ensure rule-engine stubs for non-ML domains.
    """
    try:
        from app.services.model_health_service import get_model_health_service

        result = get_model_health_service().auto_populate()
        return jsonify({"status": "ok", "result": result}), 200

    except Exception as exc:
        logger.exception("[model_health] sync error")
        return _err(str(exc), 500)


@model_health_bp.route("/status", methods=["GET"])
def status():
    """Quick liveness check  no DB required."""
    return jsonify({
        "status":    "ok",
        "service":   "model_health",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }), 200
