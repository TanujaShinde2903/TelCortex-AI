"""
Ollama LLM Provider
===================
Calls the local Ollama server's native /api/generate endpoint.

Designed for Qwen3:8B which prefixes responses with a <think>...</think>
reasoning block before emitting JSON.  The provider strips that block
automatically so callers always receive clean text.
"""

import json
import logging
import re
import time
from typing import Optional

import httpx

from app.services.llm.base_provider import LLMProvider

logger = logging.getLogger(__name__)

_OLLAMA_TIMEOUT = 120.0  # Qwen3 reasoning can take 60-90s on CPU
_MAX_RETRIES = 3


def _strip_think_block(text: str) -> str:
    """Remove Qwen3 <think>...</think> reasoning preamble from the response."""
    # Remove <think>...</think> blocks (including newlines inside)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    # Find the first JSON object or array in what remains
    match = re.search(r"[{\[]", text)
    if match:
        return text[match.start():].strip()
    return text.strip()


class OllamaProvider(LLMProvider):
    """
    Sends requests to a local Ollama server using the /api/generate endpoint.

    Args:
        url:   Base URL of the Ollama server (e.g. http://127.0.0.1:11434)
        model: Model tag to use (e.g. qwen3:8b)
    """

    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "qwen3:8b"):
        self._url = url.rstrip("/")
        self._model = model
        self._client: Optional[httpx.Client] = None

    def _get_client(self) -> httpx.Client:
        if self._client is None or self._client.is_closed:
            self._client = httpx.Client(
                timeout=_OLLAMA_TIMEOUT,
                limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
            )
        return self._client

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """
        Call Ollama /api/generate and return the response text.
        Retries up to _MAX_RETRIES times on transient connection errors.
        """
        prompt = f"{system_prompt}\n\n{user_prompt}"
        payload = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            # Qwen3 ships with a reasoning ("thinking") mode that emits a long
            # <think> preamble before the answer. On CPU this can blow past the
            # request timeout, so disable it for fast, deterministic responses.
            "think": False,
            "options": {
                "temperature": 0.3,
                "num_predict": 1024,
            },
        }
        prompt_chars = len(prompt)
        last_exc: Optional[Exception] = None

        for attempt in range(1, _MAX_RETRIES + 1):
            t_start = time.perf_counter()
            try:
                resp = self._get_client().post(
                    f"{self._url}/api/generate",
                    json=payload,
                    timeout=_OLLAMA_TIMEOUT,
                )
                resp.raise_for_status()
                data = resp.json()
                raw_text = data.get("response", "")
                cleaned = _strip_think_block(raw_text)
                latency = time.perf_counter() - t_start
                logger.info(
                    "[OLLAMA] model=%s latency=%.1fs prompt_chars=%d response_chars=%d",
                    self._model, latency, prompt_chars, len(cleaned),
                )
                return cleaned

            except httpx.ConnectError as exc:
                last_exc = exc
                logger.warning(
                    "[OLLAMA] Connection error on attempt %d/%d: %s",
                    attempt, _MAX_RETRIES, exc,
                )
            except httpx.TimeoutException as exc:
                last_exc = exc
                logger.warning(
                    "[OLLAMA] Timeout on attempt %d/%d after %.1fs",
                    attempt, _MAX_RETRIES, time.perf_counter() - t_start,
                )
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                logger.error(
                    "[OLLAMA] HTTP %d on attempt %d/%d: %s",
                    exc.response.status_code, attempt, _MAX_RETRIES, exc,
                )
                # Non-transient HTTP errors: do not retry
                raise

            except Exception as exc:
                last_exc = exc
                logger.error("[OLLAMA] Unexpected error on attempt %d: %s", attempt, exc)
                raise

            if attempt < _MAX_RETRIES:
                backoff = 2 ** attempt
                logger.info("[OLLAMA] Retrying in %ds...", backoff)
                time.sleep(backoff)

        raise RuntimeError(
            f"Ollama unavailable after {_MAX_RETRIES} attempts: {last_exc}"
        ) from last_exc

    def name(self) -> str:
        return "ollama"

    def model(self) -> str:
        return self._model
