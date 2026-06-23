"""
churn_model_registry — versioned persistence for trained churn models.

Models are stored as joblib files under backend/models/:
    churn_xgboost_v1.joblib
    churn_xgboost_v2.joblib
    ...

The registry also maintains a lightweight JSON sidecar with metadata
(version, algorithm, trained_at, metrics) to avoid loading the full model
just to check version info.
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

_MODELS_DIR = Path(__file__).resolve().parent.parent.parent / "models"


def _ensure_dir() -> Path:
    _MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return _MODELS_DIR


def _model_path(version: str) -> Path:
    return _ensure_dir() / f"churn_{version}.joblib"


def _meta_path(version: str) -> Path:
    return _ensure_dir() / f"churn_{version}.meta.json"


def save_model(model: Any, version: str, metrics_dict: dict | None = None) -> Path:
    """Persist a trained model and its metadata. Returns the saved file path."""
    import joblib

    path = _model_path(version)
    logger.info("[REGISTRY] saving model — version=%s path=%s", version, path.resolve())
    joblib.dump(model, path)
    size_kb = os.path.getsize(path) / 1024
    logger.info(
        "[REGISTRY] model file written — version=%s size=%.1f KB path=%s",
        version, size_kb, path.resolve(),
    )

    md = metrics_dict or {}
    meta = {
        "version": version,
        "algorithm": getattr(model, "algorithm", "unknown"),
        "trained_at": datetime.utcnow().isoformat() + "Z",
        # Core evaluation metrics (hold-out test split)
        "metrics": {
            k: md.get(k)
            for k in ("accuracy", "precision", "recall", "f1", "roc_auc")
        },
        # Cross-validation scores
        "cv_metrics": {
            "roc_auc_mean": md.get("cv_roc_auc_mean", 0.0),
            "roc_auc_std": md.get("cv_roc_auc_std", 0.0),
            "f1_mean": md.get("cv_f1_mean", 0.0),
            "f1_std": md.get("cv_f1_std", 0.0),
        },
        # Optimal classification threshold (maximises F1 on test split)
        "optimal_threshold": md.get("optimal_threshold", 0.5),
        # Feature name → normalised importance (top features for observability)
        "feature_importances": md.get("feature_importances", {}),
        # Dataset composition at training time
        "training_statistics": {
            "training_samples": md.get("training_samples", 0),
            "feature_count": md.get("feature_count", 0),
            "class_distribution": md.get("class_distribution", {}),
        },
        # Validation reports
        "confusion_matrix": md.get("confusion_matrix", []),
        "classification_report": md.get("classification_report_dict", {}),
    }
    meta_path = _meta_path(version)
    meta_path.write_text(json.dumps(meta, indent=2))
    logger.info(
        "[REGISTRY] metadata sidecar written — version=%s "
        "cv_auc=%.4f±%.4f optimal_threshold=%.4f path=%s",
        version,
        meta["cv_metrics"]["roc_auc_mean"],
        meta["cv_metrics"]["roc_auc_std"],
        meta["optimal_threshold"],
        meta_path.resolve(),
    )
    return path


def load_model(version: str) -> Any:
    """Load a specific model version. Raises FileNotFoundError if absent."""
    import joblib

    path = _model_path(version)
    if not path.exists():
        raise FileNotFoundError(f"Churn model version '{version}' not found at {path}")
    logger.info("Loaded churn model version '%s'", version)
    return joblib.load(path)


def load_latest_model() -> tuple[Any | None, str | None]:
    """
    Load the most recently saved model.

    Returns (model, version_str) or (None, None) if no models exist yet.
    Silently handles missing or corrupt files so the app starts cleanly.
    """
    versions = list_versions()
    if not versions:
        logger.info("No churn model found in %s — scoring will use rule fallback", _MODELS_DIR)
        return None, None

    latest = versions[-1]
    try:
        return load_model(latest), latest
    except Exception:
        logger.exception("Failed to load latest churn model '%s'", latest)
        return None, None


def _version_sort_key(v: str) -> tuple[str, int]:
    """Sort key that orders versions numerically: xgboost_v9 < xgboost_v10."""
    m = re.search(r"^(.+?)_v(\d+)$", v)
    if m:
        return (m.group(1), int(m.group(2)))
    return (v, 0)


def list_versions() -> list[str]:
    """Return sorted list of available model version strings (numeric order)."""
    d = _ensure_dir()
    versions = []
    for p in d.glob("churn_*.joblib"):
        m = re.match(r"churn_(.+)\.joblib$", p.name)
        if m:
            versions.append(m.group(1))
    versions.sort(key=_version_sort_key)
    return versions


def get_model_metadata(version: str | None = None) -> dict:
    """Return metadata for a specific version, or the latest if version is None."""
    if version is None:
        versions = list_versions()
        if not versions:
            return {}
        version = versions[-1]

    meta_file = _meta_path(version)
    if not meta_file.exists():
        return {"version": version}
    try:
        return json.loads(meta_file.read_text())
    except Exception:
        return {"version": version}


def next_version(algorithm: str = "xgboost") -> str:
    """Generate the next sequential version string, e.g. 'xgboost_v3'."""
    existing = [v for v in list_versions() if v.startswith(algorithm)]
    nums = []
    for v in existing:
        m = re.search(r"_v(\d+)$", v)
        if m:
            nums.append(int(m.group(1)))
    n = (max(nums) + 1) if nums else 1
    return f"{algorithm}_v{n}"
