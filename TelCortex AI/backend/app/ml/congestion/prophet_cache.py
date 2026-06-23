# -*- coding: utf-8 -*-
"""
congestion/prophet_cache -- In-process cache for fitted Prophet models.

Problem solved
--------------
ProphetCongestionForecaster.fit_and_forecast() calls Prophet.fit() on every
inference request.  Prophet.fit() takes 5-20 seconds, making congestion
forecasting unusable at production request rates.

Solution
--------
ProphetFitCache keeps one fitted ProphetCongestionForecaster per
(tower_id, operator_id) in process memory.  On each request it decides:

  REFIT    -- if the entry is missing, too old, or enough new data has arrived
  CACHE HIT -- call forecast_only() on the cached model (~50 ms instead of ~10 s)

Refit policy (all thresholds are configurable via environment variables):

  PROPHET_CACHE_MAX_AGE_MINUTES   (default 360 = 6 h)
      Maximum age of a cached model before forced refit regardless of data.

  PROPHET_CACHE_REFIT_THRESHOLD   (default 12)
      Minimum number of NEW data points that must have arrived since the last
      fit before a refit is scheduled.  At 10-min intervals, 12 = 2 hours of
      new data.

  PROPHET_CACHE_MIN_SERIES_LEN    (default 10)
      Minimum series length required to attempt a fit.  Requests for towers
      with fewer rows return None and let the XGBoost path carry the forecast.

Thread safety
-------------
A global RLock guards the cache dict.  A per-tower Lock prevents two
concurrent requests for the same tower from triggering duplicate refits
(only one refit runs; the other waits, then hits the freshly cached entry).

Public API
----------
    from app.ml.congestion.prophet_cache import get_prophet_cache

    result = get_prophet_cache().get_forecast(
        tower_id="TWR-001",
        series=[...],
        horizon_hours=4,
        operator_id="default",
        version="v1",
    )
    # ProphetForecastResult | None

    get_prophet_cache().invalidate("TWR-001")          # after retraining
    get_prophet_cache().invalidate_all()               # clear everything
    info = get_prophet_cache().cache_info()            # diagnostic dict
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

_LOG = "[ProphetCache]"


# ---------------------------------------------------------------------------
# Cache entry
# ---------------------------------------------------------------------------

@dataclass
class _CacheEntry:
    """Metadata for one cached fitted forecaster."""
    forecaster:    "ProphetCongestionForecaster"   # type: ignore[name-defined]
    version:       str
    fitted_at:     datetime
    sample_count:  int                    # rows used for the last fit
    last_data_ts:  Optional[datetime]     # timestamp of the latest training row
    refit_count:   int = field(default=0) # how many times this entry has been refitted


# ---------------------------------------------------------------------------
# ProphetFitCache
# ---------------------------------------------------------------------------

class ProphetFitCache:
    """
    Process-wide singleton cache for fitted ProphetCongestionForecaster instances.

    Keyed by ``"{tower_id}:{operator_id}"``.

    Refit conditions (ANY of these triggers a refit):
      1. No entry exists for the tower.
      2. Entry age exceeds MAX_AGE_MINUTES.
      3. New data beyond REFIT_THRESHOLD samples has arrived since last fit.
    """

    # -- Configurable thresholds (env-var overrides) ------------------------
    MAX_AGE_MINUTES: int    = int(os.getenv("PROPHET_CACHE_MAX_AGE_MINUTES", "360"))
    REFIT_THRESHOLD: int    = int(os.getenv("PROPHET_CACHE_REFIT_THRESHOLD", "12"))
    MIN_SERIES_LEN:  int    = int(os.getenv("PROPHET_CACHE_MIN_SERIES_LEN",  "10"))

    # -- Singleton plumbing -------------------------------------------------
    _instance: "ProphetFitCache | None" = None
    _singleton_lock = threading.Lock()

    def __new__(cls) -> "ProphetFitCache":
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._ready = False
                    cls._instance = inst
        return cls._instance

    def __init__(self) -> None:
        if self._ready:
            return
        self._cache:        dict[str, _CacheEntry]    = {}
        self._lock:         threading.RLock           = threading.RLock()
        # Per-tower locks prevent duplicate concurrent refits
        self._tower_locks:  dict[str, threading.Lock] = {}
        self._ready = True
        logger.info(
            "%s singleton created  max_age=%d min  refit_threshold=%d samples  "
            "min_series=%d rows",
            _LOG, self.MAX_AGE_MINUTES, self.REFIT_THRESHOLD, self.MIN_SERIES_LEN,
        )

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _key(tower_id: str, operator_id: str) -> str:
        return f"{tower_id}:{operator_id}"

    def _tower_lock(self, key: str) -> threading.Lock:
        """Return (creating if necessary) the per-tower refit lock."""
        with self._lock:
            if key not in self._tower_locks:
                self._tower_locks[key] = threading.Lock()
            return self._tower_locks[key]

    def _should_refit(
        self,
        entry: _CacheEntry,
        series: list[dict],
    ) -> tuple[bool, str]:
        """
        Return (should_refit, reason_string).

        Checks (in order):
          1. Model too old.
          2. Enough new data has arrived.
        """
        now = datetime.utcnow()
        age_min = (now - entry.fitted_at).total_seconds() / 60.0

        if age_min >= self.MAX_AGE_MINUTES:
            return True, f"age={age_min:.0f}min > max={self.MAX_AGE_MINUTES}min"

        if series and entry.last_data_ts is not None:
            latest_ts = series[-1].get("ts")
            if latest_ts and latest_ts > entry.last_data_ts:
                delta_min = (latest_ts - entry.last_data_ts).total_seconds() / 60.0
                new_samples = int(delta_min / 10)   # 10-min data intervals
                if new_samples >= self.REFIT_THRESHOLD:
                    return (
                        True,
                        f"new_samples={new_samples} >= threshold={self.REFIT_THRESHOLD}",
                    )

        return False, "fresh"

    def _do_refit(
        self,
        key:          str,
        tower_id:     str,
        series:       list[dict],
        horizon_hours: int,
        operator_id:  str,
        version:      str,
    ) -> "Optional[ProphetForecastResult]":  # type: ignore[name-defined]
        """
        Perform a full fit_and_forecast(), cache the result, return it.
        Must be called while holding the per-tower lock.
        """
        from app.ml.congestion.prophet_forecaster import ProphetCongestionForecaster

        prev_count = self._cache[key].refit_count if key in self._cache else 0
        logger.info(
            "%s refitting  tower=%s  samples=%d  refits_so_far=%d",
            _LOG, tower_id, len(series), prev_count,
        )
        try:
            forecaster = ProphetCongestionForecaster(tower_id)
            result = forecaster.fit_and_forecast(series, horizon_hours, version)

            last_ts = series[-1].get("ts") if series else None
            entry = _CacheEntry(
                forecaster   = forecaster,
                version      = version,
                fitted_at    = datetime.utcnow(),
                sample_count = len(series),
                last_data_ts = last_ts,
                refit_count  = prev_count + 1,
            )
            with self._lock:
                self._cache[key] = entry

            logger.info(
                "%s cached  tower=%s  peak_util=%.1f%%  conf=%.3f  "
                "mae=%.2f  total_refits=%d",
                _LOG, tower_id,
                result.peak_utilization, result.confidence_score,
                result.mae, entry.refit_count,
            )
            return result
        except Exception:
            logger.exception("%s fit_and_forecast failed  tower=%s", _LOG, tower_id)
            return None

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def get_forecast(
        self,
        tower_id:     str,
        series:       list[dict],
        horizon_hours: int = 4,
        operator_id:  str  = "default",
        version:      str  = "v1",
    ) -> "Optional[ProphetForecastResult]":  # type: ignore[name-defined]
        """
        Return a horizon forecast for ``tower_id``.

        Fast path (cache hit): ~50 ms  calls ``forecast_only()`` on the
        cached fitted model; skips Prophet.fit().

        Slow path (cache miss or stale): ~5-20 s  calls ``fit_and_forecast()``,
        caches the fitted model, returns the result.

        Returns None when Prophet is unavailable, the series is too short, or
        the fit fails.
        """
        if len(series) < self.MIN_SERIES_LEN:
            logger.debug(
                "%s skip  series too short (%d < %d)  tower=%s",
                _LOG, len(series), self.MIN_SERIES_LEN, tower_id,
            )
            return None

        key = self._key(tower_id, operator_id)

        # ?? Read current cache state (brief lock) ??????????????????????? #
        with self._lock:
            entry = self._cache.get(key)

        # ?? Decide refit vs cache-hit ???????????????????????????????????? #
        if entry is None:
            needs_refit, reason = True, "no_entry"
        else:
            needs_refit, reason = self._should_refit(entry, series)

        if needs_refit:
            tlock = self._tower_lock(key)
            # Only one thread refits per tower; others wait then hit the fresh cache
            with tlock:
                # Double-check after acquiring the per-tower lock
                with self._lock:
                    entry = self._cache.get(key)
                if entry is None:
                    needs_refit, reason = True, "no_entry"
                else:
                    needs_refit, reason = self._should_refit(entry, series)

                if needs_refit:
                    logger.info(
                        "%s refit triggered  tower=%s  reason=%s",
                        _LOG, tower_id, reason,
                    )
                    result = self._do_refit(
                        key, tower_id, series, horizon_hours, operator_id, version
                    )
                    if result is not None:
                        return result
                    # Refit failed  fall through to stale cache if available
                    with self._lock:
                        entry = self._cache.get(key)
                else:
                    # Another thread already refitted; re-read entry
                    with self._lock:
                        entry = self._cache.get(key)

        # ?? Fast path: forecast-only on cached model ????????????????????? #
        if entry is not None and entry.forecaster.is_fitted():
            try:
                age_min = (
                    datetime.utcnow() - entry.fitted_at
                ).total_seconds() / 60.0
                logger.debug(
                    "%s cache hit  tower=%s  age=%.1f min  refit_count=%d",
                    _LOG, tower_id, age_min, entry.refit_count,
                )
                return entry.forecaster.forecast_only(
                    series, horizon_hours, entry.version
                )
            except Exception:
                logger.exception(
                    "%s forecast_only failed  tower=%s   evicting entry",
                    _LOG, tower_id,
                )
                # Evict bad entry so next request triggers a fresh refit
                with self._lock:
                    self._cache.pop(key, None)

        logger.warning(
            "%s no usable model for tower=%s (series=%d rows)",
            _LOG, tower_id, len(series),
        )
        return None

    def invalidate(self, tower_id: str, operator_id: str = "default") -> bool:
        """
        Remove a tower's cached model from memory.

        Call this after a Prophet model is retrained for that tower so the
        next inference request triggers a fresh fit from the new data.

        Returns True if an entry was evicted, False if it wasn't cached.
        """
        key = self._key(tower_id, operator_id)
        with self._lock:
            existed = key in self._cache
            self._cache.pop(key, None)
        if existed:
            logger.info("%s invalidated  tower=%s  operator=%s", _LOG, tower_id, operator_id)
        return existed

    def invalidate_all(self) -> int:
        """
        Clear all cached models.

        Returns the number of entries evicted.
        Useful after bulk retraining or when restarting the forecasting pipeline.
        """
        with self._lock:
            n = len(self._cache)
            self._cache.clear()
            self._tower_locks.clear()
        logger.info("%s invalidate_all  evicted %d entries", _LOG, n)
        return n

    def cache_info(self) -> dict:
        """
        Return a diagnostic snapshot of the cache.

        Suitable for logging, monitoring dashboards, or the
        GET /api/congestion/cache/info endpoint.
        """
        from app.ml.congestion.prophet_forecaster import ProphetForecastResult  # noqa: F401

        with self._lock:
            now = datetime.utcnow()
            entries = []
            for key, e in self._cache.items():
                age_min = (now - e.fitted_at).total_seconds() / 60.0
                next_refit_in = max(0.0, self.MAX_AGE_MINUTES - age_min)
                entries.append({
                    "tower_id":          e.forecaster.tower_id,
                    "operator_id":       key.split(":", 1)[1] if ":" in key else "default",
                    "version":           e.version,
                    "fitted_at":         e.fitted_at.isoformat(),
                    "age_minutes":       round(age_min, 1),
                    "next_refit_in_min": round(next_refit_in, 1),
                    "sample_count":      e.sample_count,
                    "last_data_ts":      e.last_data_ts.isoformat() if e.last_data_ts else None,
                    "is_fitted":         e.forecaster.is_fitted(),
                    "refit_count":       e.refit_count,
                })
            return {
                "cached_towers":    len(self._cache),
                "max_age_minutes":  self.MAX_AGE_MINUTES,
                "refit_threshold":  self.REFIT_THRESHOLD,
                "min_series_len":   self.MIN_SERIES_LEN,
                "entries":          entries,
            }


# ---------------------------------------------------------------------------
# Module-level accessor
# ---------------------------------------------------------------------------

def get_prophet_cache() -> ProphetFitCache:
    """Return the process-wide ProphetFitCache singleton."""
    return ProphetFitCache()
