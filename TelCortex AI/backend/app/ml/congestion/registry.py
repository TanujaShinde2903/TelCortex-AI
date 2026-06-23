"""
congestion/registry — Versioned persistence for congestion forecasting models.

Storage layout under backend/congestion_models/:
  congestion_xgboost_v1.joblib          — global XGBoost model
  congestion_xgboost_v1.meta.json       — metrics + feature importances sidecar
  congestion_prophet_TWR001_v1.joblib   — per-tower Prophet model
  congestion_prophet_TWR001_v1.meta.json

Version strings:  "xgboost_v3"  |  "prophet_TWR001_v2"
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_MODELS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "congestion_models"


def _ensure_dir() -> Path:
    _MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return _MODELS_DIR


def _model_path(version: str) -> Path:
    return _ensure_dir() / f"congestion_{version}.joblib"


def _meta_path(version: str) -> Path:
    return _ensure_dir() / f"congestion_{version}.meta.json"


# ── Save / Load ────────────────────────────────────────────────────────── #

def save_model(model: Any, version: str, metrics_dict: dict | None = None) -> Path:
    """Persist a trained model and its metadata sidecar. Returns the model path."""
    import joblib

    path = _model_path(version)
    logger.info("[CONG-REGISTRY] saving — version=%s path=%s", version, path.resolve())
    joblib.dump(model, path)
    size_kb = os.path.getsize(path) / 1024
    logger.info(
        "[CONG-REGISTRY] written — version=%s size=%.1f KB", version, size_kb
    )

    md = metrics_dict or {}
    meta = {
        "version": version,
        "algorithm": getattr(model, "algorithm", "unknown"),
        "trained_at": datetime.utcnow().isoformat() + "Z",
        "metrics": {
            k: md.get(k)
            for k in ("mae", "rmse", "mape", "r2",
                      "congestion_precision", "congestion_recall",
                      "congestion_f1", "congestion_auc")
        },
        "training_statistics": {
            "training_samples": md.get("training_samples", 0),
            "test_samples": md.get("test_samples", 0),
            "feature_count": md.get("feature_count", 23),
        },
        "feature_importances": md.get("feature_importances", {}),
        "notes": md.get("notes", ""),
    }
    meta_p = _meta_path(version)
    meta_p.write_text(json.dumps(meta, indent=2))
    logger.info("[CONG-REGISTRY] sidecar written — %s", meta_p.resolve())
    return path


def load_model(version: str) -> Any:
    import joblib
    path = _model_path(version)
    if not path.exists():
        raise FileNotFoundError(f"Congestion model '{version}' not found at {path}")
    return joblib.load(path)


def load_latest_xgboost_model() -> tuple[Any | None, str | None]:
    """Load the most recent global XGBoost model."""
    versions = [v for v in list_versions() if v.startswith("xgboost")]
    if not versions:
        logger.info("[CONG-REGISTRY] no XGBoost model found — forecast will use rule fallback")
        return None, None
    latest = versions[-1]
    try:
        return load_model(latest), latest
    except Exception:
        logger.exception("[CONG-REGISTRY] failed to load %s", latest)
        return None, None


def load_prophet_model(tower_id: str) -> tuple[Any | None, str | None]:
    """Load the most recent Prophet model for a specific tower."""
    safe_id = tower_id.replace("-", "").replace(" ", "_").upper()
    prefix = f"prophet_{safe_id}"
    versions = [v for v in list_versions() if v.startswith(prefix)]
    if not versions:
        return None, None
    latest = versions[-1]
    try:
        return load_model(latest), latest
    except Exception:
        logger.exception("[CONG-REGISTRY] prophet load failed for tower=%s", tower_id)
        return None, None


# ── Version management ─────────────────────────────────────────────────── #

def _version_sort_key(v: str) -> tuple[str, int]:
    m = re.search(r"^(.+?)_v(\d+)$", v)
    return (m.group(1), int(m.group(2))) if m else (v, 0)


def list_versions() -> list[str]:
    d = _ensure_dir()
    versions = []
    for p in d.glob("congestion_*.joblib"):
        m = re.match(r"congestion_(.+)\.joblib$", p.name)
        if m:
            versions.append(m.group(1))
    versions.sort(key=_version_sort_key)
    return versions


def next_version(prefix: str) -> str:
    """Generate next version string e.g. 'xgboost_v3' or 'prophet_TWR001_v2'."""
    existing = [v for v in list_versions() if v.startswith(prefix)]
    nums = []
    for v in existing:
        m = re.search(r"_v(\d+)$", v)
        if m:
            nums.append(int(m.group(1)))
    n = (max(nums) + 1) if nums else 1
    return f"{prefix}_v{n}"


def get_model_metadata(version: str) -> dict:
    meta_file = _meta_path(version)
    if not meta_file.exists():
        return {"version": version}
    try:
        return json.loads(meta_file.read_text())
    except Exception:
        return {"version": version}


def prophet_version_prefix(tower_id: str) -> str:
    safe_id = tower_id.replace("-", "").replace(" ", "_").upper()
    return f"prophet_{safe_id}"
