import time
import logging
import json
import httpx
from abc import ABC, abstractmethod
from flask import current_app

logger = logging.getLogger(__name__)

_shared_client = None


def _get_http_client():
    global _shared_client
    if _shared_client is None:
        _shared_client = httpx.Client(
            timeout=30.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _shared_client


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

    def analyze(self, cdr_data: dict, profile: dict = None) -> dict:
        self._start_time = time.perf_counter()

        groq_key = current_app.config.get("GROQ_API_KEY", "")
        if groq_key:
            try:
                return self._llm_analysis(cdr_data, groq_key, profile)
            except Exception as e:
                logger.warning("LLM analysis failed for %s, falling back to rules: %s", self.agent_type, e)

        result = self.rule_based_analysis(cdr_data, profile)
        result["processing_time_ms"] = self._elapsed_ms()
        result["engine"] = "rule_based"
        return result

    def _llm_analysis(self, cdr_data: dict, api_key: str, profile: dict = None) -> dict:
        system_prompt = self.get_system_prompt()
        user_prompt = self.build_analysis_prompt(cdr_data, profile)

        client = _get_http_client()
        response = client.post(
            current_app.config["GROQ_API_URL"],
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": current_app.config["GROQ_MODEL"],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 1024,
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()

        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)

        result.setdefault("risk_score", 0)
        result.setdefault("confidence", 0.8)
        result.setdefault("findings", [])
        result.setdefault("recommendations", [])
        result["processing_time_ms"] = self._elapsed_ms()
        result["engine"] = "groq_llm"
        return result

    def _elapsed_ms(self) -> int:
        return int((time.perf_counter() - self._start_time) * 1000)

    def _clamp_score(self, score: float) -> float:
        return max(0.0, min(100.0, round(score, 1)))
