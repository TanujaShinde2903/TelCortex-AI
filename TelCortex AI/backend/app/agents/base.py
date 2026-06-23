"""
LLM-first agent base with circuit-breaker rate protection.

Execution flow:
  1. Circuit breaker OPEN?  → skip LLM, use rule-based immediately.
  2. Acquire rate-limiter slot (max concurrency + min gap between calls).
  3. Call LLM (max 3 attempts with exponential back-off on 429).
  4. On any failure → rule_based_fallback, log reason.
  5. Three consecutive 429s → open circuit, all agents switch to rule-based
     for CIRCUIT_RESET_SECONDS (default 5 min), then auto-retry LLM.
"""

import time
import logging
import json
import threading
import httpx
from abc import ABC, abstractmethod
from flask import current_app

logger = logging.getLogger(__name__)

# ─── Rate-limiter globals ─────────────────────────────────────────────────────
_rl_lock = threading.Condition(threading.Lock())
_active_llm_calls: int = 0
_last_llm_exit_time: float = 0.0
_global_backoff_until: float = 0.0

LLM_TIMEOUT_SECONDS: float = 120.0  # Ollama/Qwen3 can take 60-90s on CPU
LLM_MAX_ATTEMPTS: int = 3
LLM_MAX_CONCURRENT: int = 5      # allow all agents to call Ollama in parallel
LLM_MIN_GAP_SECONDS: float = 0.0 # no rate limit for local Ollama
LLM_SLOT_DEADLINE: float = 300.0  # 5 min max wait — accommodates slow CPU inference

# ─── Circuit-breaker globals ──────────────────────────────────────────────────
_circuit_broken: bool = False
_circuit_broken_until: float = 0.0
_consecutive_429s: int = 0
_CIRCUIT_BREAK_THRESHOLD: int = 3   # open after this many back-to-back 429s
_CIRCUIT_RESET_SECONDS: float = 300.0  # auto-retry after 5 minutes


# ─── Public helpers ───────────────────────────────────────────────────────────

def _configure_rate_limiter(max_concurrent: int, min_gap: float):
    global LLM_MAX_CONCURRENT, LLM_MIN_GAP_SECONDS
    LLM_MAX_CONCURRENT = max_concurrent
    LLM_MIN_GAP_SECONDS = min_gap


def _is_circuit_broken() -> bool:
    """Return True if the circuit is currently open (LLM calls should be skipped)."""
    global _circuit_broken, _circuit_broken_until, _consecutive_429s
    with _rl_lock:
        if _circuit_broken and time.time() >= _circuit_broken_until:
            _circuit_broken = False
            _consecutive_429s = 0
            logger.info("[LLM_CIRCUIT_RETRY] Cooldown elapsed — attempting LLM again")
            _rl_lock.notify_all()
        return _circuit_broken


def _record_429():
    """Called every time any agent receives a 429.  Opens the circuit after threshold."""
    global _circuit_broken, _circuit_broken_until, _consecutive_429s
    with _rl_lock:
        _consecutive_429s += 1
        if not _circuit_broken and _consecutive_429s >= _CIRCUIT_BREAK_THRESHOLD:
            _circuit_broken = True
            _circuit_broken_until = time.time() + _CIRCUIT_RESET_SECONDS
            logger.warning(
                "[LLM_CIRCUIT_OPEN] %d consecutive 429s — daily/rate limit exhausted. "
                "Switching ALL agents to rule-based for %.0f minutes. "
                "LLM will auto-retry after that.",
                _consecutive_429s,
                _CIRCUIT_RESET_SECONDS / 60,
            )
        _rl_lock.notify_all()


def _record_llm_success():
    """Called on a successful LLM response.  Resets the 429 streak."""
    global _consecutive_429s, _circuit_broken
    with _rl_lock:
        if _consecutive_429s > 0 or _circuit_broken:
            logger.info("[LLM_CIRCUIT_CLOSED] LLM responding — circuit closed")
        _consecutive_429s = 0
        _circuit_broken = False
        _rl_lock.notify_all()


def _set_global_backoff(seconds: float):
    global _global_backoff_until
    with _rl_lock:
        target = time.time() + seconds
        if target > _global_backoff_until:
            _global_backoff_until = target
        _rl_lock.notify_all()


def _enter_llm_call(agent_name: str = "?"):
    """Block until it is safe to fire a new LLM request, or raise if too long."""
    global _active_llm_calls, _last_llm_exit_time
    deadline = time.time() + LLM_SLOT_DEADLINE
    with _rl_lock:
        while True:
            now = time.time()

            if now > deadline:
                raise RuntimeError(
                    f"LLM slot wait exceeded {LLM_SLOT_DEADLINE:.0f}s — "
                    "API quota likely exhausted (triggering rule-based fallback)"
                )

            # If circuit opens while we're waiting, bail out immediately
            if _circuit_broken and now < _circuit_broken_until:
                raise RuntimeError("LLM circuit breaker open — using rule-based fallback")

            # Global 429 back-off
            remaining_backoff = _global_backoff_until - now
            if remaining_backoff > 0:
                wait = min(remaining_backoff + 0.05, deadline - now)
                if wait > 0:
                    logger.info("[LLM_BACKOFF] %s waiting %.1fs (global 429 cooldown)", agent_name, remaining_backoff)
                    _rl_lock.wait(timeout=wait)
                continue

            # Concurrency cap
            if _active_llm_calls >= LLM_MAX_CONCURRENT:
                _rl_lock.wait(timeout=min(2.0, deadline - now))
                continue

            # Minimum gap between successive calls
            gap = now - _last_llm_exit_time
            if gap < LLM_MIN_GAP_SECONDS:
                wait = min(LLM_MIN_GAP_SECONDS - gap + 0.05, deadline - now)
                _rl_lock.wait(timeout=wait)
                continue

            _active_llm_calls += 1
            return


def _exit_llm_call():
    global _active_llm_calls, _last_llm_exit_time
    with _rl_lock:
        _active_llm_calls = max(0, _active_llm_calls - 1)
        _last_llm_exit_time = time.time()
        _rl_lock.notify_all()


# ─── HTTP client ──────────────────────────────────────────────────────────────

_shared_client = None


def _get_http_client():
    global _shared_client
    if _shared_client is None:
        _shared_client = httpx.Client(
            timeout=LLM_TIMEOUT_SECONDS,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _shared_client


# ─── Fallback-reason classifier ───────────────────────────────────────────────

def _extract_fallback_reason(exc: Exception) -> str:
    msg = str(exc)
    name = type(exc).__name__
    if "circuit breaker" in msg.lower() or "circuit_open" in msg.lower():
        return "LLM Circuit Breaker Open (rate limit exhausted)"
    if "quota" in msg.lower() or "slot wait exceeded" in msg.lower():
        return "LLM API Quota Exhausted"
    if "429" in msg or "rate limit" in msg.lower():
        return "LLM Rate Limit"
    if "timeout" in msg.lower() or "timed out" in msg.lower() or "ReadTimeout" in name:
        return "LLM API Timeout"
    if "JSONDecodeError" in name or ("json" in msg.lower() and "decode" in msg.lower()):
        return "Invalid JSON Response"
    if "connect" in msg.lower() or "ConnectionError" in name or "NetworkError" in name:
        return "LLM Server Connection Error"
    if "401" in msg or "403" in msg or "unauthorized" in msg.lower():
        return "Authentication Error"
    if "500" in msg or "502" in msg or "503" in msg:
        return "LLM Server Error"
    return f"{name}: {msg[:120]}"


# ─── BaseAgent ────────────────────────────────────────────────────────────────

class BaseAgent(ABC):
    agent_type: str = "base"
    description: str = "Base agent"

    def __init__(self):
        self._start_time = 0

    @abstractmethod
    def get_system_prompt(self) -> str:
        pass

    @abstractmethod
    def build_analysis_prompt(self, cdr_data: dict, profile: dict = None) -> str:
        pass

    @abstractmethod
    def rule_based_analysis(self, cdr_data: dict, profile: dict = None) -> dict:
        pass

    def analyze(self, cdr_data: dict, profile: dict = None, use_llm: bool = True) -> dict:
        self._start_time = time.perf_counter()

        if use_llm:
            # Skip LLM entirely if circuit is open (quota / connectivity exhausted)
            if not _is_circuit_broken():
                logger.info("[LLM_START] %s", self.agent_type)
                llm_start = time.perf_counter()
                try:
                    result = self._llm_analysis(cdr_data, api_key="", profile=profile)
                    llm_ms = int((time.perf_counter() - llm_start) * 1000)
                    result["engine"] = "llm"
                    result["llm_latency_ms"] = llm_ms
                    result["rule_latency_ms"] = 0
                    result["processing_time_ms"] = self._elapsed_ms()
                    logger.info("[LLM_SUCCESS] %s (%.2fs)", self.agent_type, llm_ms / 1000)
                    _record_llm_success()
                    return result
                except Exception as exc:
                    llm_ms = int((time.perf_counter() - llm_start) * 1000)
                    fallback_reason = _extract_fallback_reason(exc)
                    logger.warning(
                        "[LLM_FAILURE] %s after %.2fs — %s",
                        self.agent_type, llm_ms / 1000, fallback_reason,
                    )

                    rule_start = time.perf_counter()
                    result = self.rule_based_analysis(cdr_data, profile)
                    rule_ms = int((time.perf_counter() - rule_start) * 1000)
                    result["engine"] = "rule_based_fallback"
                    result["fallback_reason"] = fallback_reason
                    result["llm_latency_ms"] = llm_ms
                    result["rule_latency_ms"] = rule_ms
                    result["processing_time_ms"] = self._elapsed_ms()
                    logger.info("[RULE_FALLBACK] %s (rule took %.2fs)", self.agent_type, rule_ms / 1000)
                    return result

        rule_start = time.perf_counter()
        result = self.rule_based_analysis(cdr_data, profile)
        rule_ms = int((time.perf_counter() - rule_start) * 1000)
        circuit_open = _is_circuit_broken()
        result["engine"] = "rule_based_fallback" if circuit_open else "rule_based"
        result["fallback_reason"] = "LLM Circuit Breaker Open — quota exhausted, auto-retry in 5 min" if circuit_open else None
        result["llm_latency_ms"] = 0
        result["rule_latency_ms"] = rule_ms
        result["processing_time_ms"] = self._elapsed_ms()
        return result

    def _llm_analysis(self, cdr_data: dict, api_key: str, profile: dict = None) -> dict:
        from app.services.llm.provider_factory import get_llm_provider
        system_prompt = self.get_system_prompt()
        user_prompt = self.build_analysis_prompt(cdr_data, profile)
        app_config = dict(current_app.config)
        provider = get_llm_provider(app_config)
        last_exc = None

        for attempt in range(LLM_MAX_ATTEMPTS):
            if attempt > 0:
                wait = 2 ** attempt
                logger.info(
                    "[LLM_RETRY] %s attempt %d/%d, waiting %ds",
                    self.agent_type, attempt + 1, LLM_MAX_ATTEMPTS, wait,
                )
                time.sleep(wait)

            # Acquire rate-limiter slot (raises if circuit is open or wait too long)
            _enter_llm_call(self.agent_type)
            try:
                raw = provider.generate(system_prompt, user_prompt)
            finally:
                _exit_llm_call()

            try:
                result = json.loads(raw)
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "[LLM_JSON] %s attempt %d — JSON parse error: %s",
                    self.agent_type, attempt + 1, exc,
                )
                if attempt == LLM_MAX_ATTEMPTS - 1:
                    raise last_exc
                continue

            result.setdefault("risk_score", 0)
            result.setdefault("confidence", 0.8)
            result.setdefault("findings", [])
            result.setdefault("recommendations", [])
            return result

        raise last_exc

    def _elapsed_ms(self) -> int:
        return int((time.perf_counter() - self._start_time) * 1000)

    def _clamp_score(self, score: float) -> float:
        return max(0.0, min(100.0, round(score, 1)))
