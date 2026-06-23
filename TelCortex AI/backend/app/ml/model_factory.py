"""
model_factory — single call-site that knows about concrete algorithm classes.

Usage:
    model = get_model()                       # reads CHURN_MODEL_ALGORITHM env var (default: xgboost)
    model = get_model("lightgbm")             # explicit override
    model = get_model("random_forest")        # sklearn fallback

Switching algorithms never requires changes outside this file.
"""
from __future__ import annotations

import logging
import os

from app.ml.base_model import BaseChurnModel

logger = logging.getLogger(__name__)

_ALGORITHM_MAP = {
    "xgboost": "app.ml.xgboost_model.XGBoostChurnModel",
    "lightgbm": "app.ml.lightgbm_model.LightGBMChurnModel",
    "random_forest": "app.ml.random_forest_model.RandomForestChurnModel",
}


def get_model(algorithm: str | None = None) -> BaseChurnModel:
    """
    Return a fresh (untrained) instance of the requested churn model.

    Args:
        algorithm: One of 'xgboost', 'lightgbm', 'random_forest'.
                   Falls back to CHURN_MODEL_ALGORITHM env var, then 'xgboost'.
    """
    resolved = (
        algorithm
        or os.environ.get("CHURN_MODEL_ALGORITHM", "xgboost")
    ).lower().strip()

    path = _ALGORITHM_MAP.get(resolved)
    if path is None:
        raise ValueError(
            f"Unknown churn model algorithm: '{resolved}'. "
            f"Supported: {list(_ALGORITHM_MAP)}"
        )

    module_path, class_name = path.rsplit(".", 1)
    import importlib
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)
    logger.debug("Creating churn model: %s", path)
    return cls()
