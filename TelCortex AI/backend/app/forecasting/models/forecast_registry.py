"""
forecast_registry — versioned persistence for trained forecasting models.

Models are stored as joblib bundles under backend/forecast_models/:
    forecast_xgboost_arpu_v1.joblib
    forecast_prophet_churn_rate_v2.joblib
    ...

Each model file bundles both the trained BaseForecastModel and the
fitted FeaturePipeline so they can be reloaded together for inference.

A JSON sidecar records metadata (algorithm, target, trained_at, metrics,
config) to allow version listing without loading the full model.

Pattern mirrors app/ml/churn_model_registry.py for consistency.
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

_FORECAST_MODELS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "forecast_models"


class ForecastRegistry:
    """
    Versioned model registry for the forecasting package.

    All paths are scoped under backend/forecast_models/ to keep forecast
    artefacts separate from churn model artefacts in backend/models/.
    """

    def __init__(self, models_dir: Path | None = None) -> None:
        self._dir = models_dir or _FORECAST_MODELS_DIR
        self._ensure_dir()

    # ------------------------------------------------------------------ #
    # Directory helpers                                                    #
    # ------------------------------------------------------------------ #

    def _ensure_dir(self) -> Path:
        self._dir.mkdir(parents=True, exist_ok=True)
        return self._dir

    def _model_path(self, version: str) -> Path:
        return self._dir / f"forecast_{version}.joblib"

    def _meta_path(self, version: str) -> Path:
        return self._dir / f"forecast_{version}.meta.json"

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def save_model(
        self,
        model: Any,
        pipeline: Any,
        version: str,
        config: Any = None,
        metrics_dict: dict | None = None,
    ) -> Path:
        """
        Persist a trained model bundle (model + pipeline) and its metadata.

        Args:
            model:        Fitted BaseForecastModel instance.
            pipeline:     Fitted FeaturePipeline instance.
            version:      Version string, e.g. "xgboost_arpu_v3".
            config:       TrainerConfig used for this run (serialised via to_dict()).
            metrics_dict: Validation metrics to store in sidecar.

        Returns:
            Path to the saved .joblib file.
        """
        import joblib

        path = self._model_path(version)
        bundle = {"model": model, "pipeline": pipeline}

        logger.info("[ForecastRegistry] saving — version=%s path=%s", version, path.resolve())
        joblib.dump(bundle, path)
        size_kb = os.path.getsize(path) / 1024
        logger.info(
            "[ForecastRegistry] saved — version=%s size=%.1f KB",
            version, size_kb,
        )

        meta = {
            "version": version,
            "algorithm": getattr(model, "algorithm", "unknown"),
            "target_metric": getattr(config, "target_metric", "") if config else "",
            "operator_id": getattr(config, "operator_id", "default") if config else "default",
            "trained_at": datetime.utcnow().isoformat() + "Z",
            "metrics": metrics_dict or {},
            "config": config.to_dict() if config and hasattr(config, "to_dict") else {},
        }
        meta_path = self._meta_path(version)
        meta_path.write_text(json.dumps(meta, indent=2))
        logger.info(
            "[ForecastRegistry] metadata sidecar written — path=%s", meta_path.resolve()
        )
        return path

    def load_model(self, version: str) -> tuple[Any, Any]:
        """
        Load a specific version.

        Returns:
            (BaseForecastModel, FeaturePipeline) tuple.

        Raises:
            FileNotFoundError if the version does not exist.
        """
        import joblib

        path = self._model_path(version)
        if not path.exists():
            raise FileNotFoundError(
                f"Forecast model version '{version}' not found at {path}"
            )
        bundle = joblib.load(path)
        logger.info("[ForecastRegistry] loaded — version=%s", version)
        return bundle["model"], bundle["pipeline"]

    def load_latest_model(
        self,
        algorithm: str | None = None,
        target: str | None = None,
    ) -> tuple[Any | None, Any | None, str | None]:
        """
        Load the most recently saved model, optionally filtered by algorithm
        and/or target metric.

        Returns:
            (model, pipeline, version_str) or (None, None, None) if no match.
        """
        versions = self.list_versions(algorithm=algorithm, target=target)
        if not versions:
            logger.info(
                "[ForecastRegistry] no models found — algorithm=%s target=%s",
                algorithm, target,
            )
            return None, None, None

        latest = versions[-1]
        try:
            model, pipeline = self.load_model(latest)
            return model, pipeline, latest
        except Exception:
            logger.exception(
                "[ForecastRegistry] failed to load latest model '%s'", latest
            )
            return None, None, None

    def list_versions(
        self,
        algorithm: str | None = None,
        target: str | None = None,
    ) -> list[str]:
        """
        Return sorted list of available version strings, optionally filtered.

        Args:
            algorithm: If provided, only versions for this algorithm are returned.
            target:    If provided, only versions for this target metric are returned.
        """
        versions = []
        for p in self._dir.glob("forecast_*.joblib"):
            m = re.match(r"forecast_(.+)\.joblib$", p.name)
            if m:
                versions.append(m.group(1))

        if algorithm:
            versions = [v for v in versions if v.startswith(algorithm)]
        if target:
            versions = [v for v in versions if f"_{target}_" in v]

        versions.sort()
        return versions

    def get_model_metadata(self, version: str | None = None) -> dict:
        """
        Return metadata for a specific version, or the latest if version is None.
        Returns an empty dict if no models exist or the sidecar is missing.
        """
        if version is None:
            versions = self.list_versions()
            if not versions:
                return {}
            version = versions[-1]

        meta_file = self._meta_path(version)
        if not meta_file.exists():
            return {"version": version}
        try:
            return json.loads(meta_file.read_text())
        except Exception:
            logger.exception(
                "[ForecastRegistry] failed to read metadata for '%s'", version
            )
            return {"version": version}

    def next_version(self, algorithm: str = "xgboost", target: str = "arpu") -> str:
        """
        Generate the next sequential version string.

        Example: "xgboost_arpu_v3"
        """
        prefix = f"{algorithm}_{target}"
        existing = [v for v in self.list_versions() if v.startswith(prefix)]
        nums = []
        for v in existing:
            m = re.search(r"_v(\d+)$", v)
            if m:
                nums.append(int(m.group(1)))
        n = (max(nums) + 1) if nums else 1
        return f"{prefix}_v{n}"

    def delete_version(self, version: str) -> None:
        """Remove a model version and its sidecar. Silent if not found."""
        for p in [self._model_path(version), self._meta_path(version)]:
            if p.exists():
                p.unlink()
                logger.info("[ForecastRegistry] deleted — %s", p.name)
