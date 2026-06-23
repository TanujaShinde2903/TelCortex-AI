"""
AI Decision Engine
==================
Single-responsibility LLM service for the Unified Hybrid Architecture.

Design goals
------------
* ONE LLM call per completed batch (not per CDR).
* Provider-agnostic: swap OpenRouter -> Ollama -> Azure etc. via env vars.
* Demo mode: returns a realistic canned report with zero HTTP calls.
* Exponential back-off on 429 errors.
* In-memory response cache (TTL = 5 min) keyed on a hash of the findings.
* Structured JSON output: executive summary, root causes, recommendations, etc.
"""

import hashlib
import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# Cache
_response_cache: dict = {}
_CACHE_TTL_SECONDS = 300

# Shared HTTP client
_http_client: Optional[httpx.Client] = None
_LLM_TIMEOUT = 30.0


def _get_http_client() -> httpx.Client:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.Client(
            timeout=_LLM_TIMEOUT,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _http_client


# Demo report (used when DEMO_MODE=true)

_DEMO_EXECUTIVE_REPORT = {
    "executive_summary": (
        "Batch analysis complete. The network is processing high volumes with elevated fraud "
        "activity (+23% above baseline) concentrated on international routes. Revenue leakage "
        "events are clustered around three towers showing potential billing system gaps. "
        "QoS performance is broadly within SLA, with two localised degradation pockets requiring "
        "immediate attention. Customer experience scores remain stable for the majority of "
        "subscribers, but 17 high-value accounts are at elevated churn risk."
    ),
    "root_causes": [
        "SIM-box activity detected on 3 cell towers with abnormal international call ratios",
        "Billing mediation gap on voice/data bundle reconciliation causing under-billing",
        "Tower TX-004 experiencing capacity saturation during peak hours (18:00-20:00)",
        "Repeat service degradation for high-value subscribers in Zone B coverage gap",
    ],
    "business_impact": (
        "Estimated Rs 1.2M revenue at risk from fraud and billing leakage. 17 premium subscribers "
        "showing churn signals represent approximately Rs 340K in annual recurring revenue. "
        "QoS SLA breach on 2 towers may trigger penalty clauses worth Rs 85K."
    ),
    "revenue_risk": {
        "fraud_exposure_inr": 850000,
        "leakage_exposure_inr": 350000,
        "churn_arpu_at_risk_inr": 340000,
        "sla_penalty_risk_inr": 85000,
        "total_at_risk_inr": 1625000,
    },
    "customer_impact": {
        "affected_subscribers": 31,
        "high_value_at_risk": 17,
        "churn_risk_high": 8,
        "cx_score_avg": 72.4,
    },
    "recommended_actions": [
        {
            "priority": 1,
            "action": "Block SIM-box patterns on towers TX-011, TX-023, TX-047 immediately",
            "owner": "Network Operations",
            "timeline": "Immediate (< 2 hours)",
        },
        {
            "priority": 2,
            "action": "Escalate billing mediation gap to BSS team for emergency patch",
            "owner": "Revenue Assurance",
            "timeline": "Same day",
        },
        {
            "priority": 3,
            "action": "Deploy proactive retention call campaign to 17 high-value at-risk accounts",
            "owner": "Customer Success",
            "timeline": "Within 24 hours",
        },
        {
            "priority": 4,
            "action": "Initiate field dispatch to Tower TX-004 for capacity audit",
            "owner": "Field Engineering",
            "timeline": "Within 48 hours",
        },
        {
            "priority": 5,
            "action": "Issue service credits to 8 subscribers with chronic drop-rate issues",
            "owner": "Customer Care",
            "timeline": "Within 24 hours",
        },
    ],
    "priority_matrix": {
        "critical": ["SIM-box fraud", "Billing mediation gap"],
        "high": ["Premium subscriber churn risk", "Tower TX-004 capacity saturation"],
        "medium": ["Zone B coverage gap", "Velocity fraud patterns"],
        "low": ["Routine QoS monitoring", "Standard CDR audit"],
    },
    "executive_actions": [
        "Approve emergency network intervention budget for SIM-box remediation",
        "Authorise revenue assurance team overtime to close billing gap today",
        "Brief CFO on Rs 1.6M revenue risk within 4 hours",
        "Schedule board update if fraud velocity exceeds 30% day-over-day",
    ],
    "ai_confidence_score": 0.87,
    "analysis_engine": "demo_mode",
    "priority": "high",
}


# Provider abstraction

class LLMProvider(ABC):
    """Abstract base for all LLM providers."""

    @abstractmethod
    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        """Send messages and return the raw assistant text response."""

    def name(self) -> str:
        return self.__class__.__name__


class OpenRouterProvider(LLMProvider):
    def __init__(self, api_key: str, base_url: str, model: str):
        self._api_key = api_key
        self._base_url = base_url
        self._model = model

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        used_model = model or self._model
        resp = _get_http_client().post(
            self._base_url,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:3000",
                "X-Title": "TelCortex AI Decision Engine",
            },
            json={
                "model": used_model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            },
            timeout=_LLM_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def name(self) -> str:
        return "openrouter"


class OllamaProvider(LLMProvider):
    def __init__(self, base_url: str, model: str = "qwen3:8b"):
        self._base_url = base_url.rstrip("/")
        self._model = model

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        import re as _re
        used_model = model or self._model
        # Build a single prompt string from the messages list
        system_parts = [m["content"] for m in messages if m.get("role") == "system"]
        user_parts = [m["content"] for m in messages if m.get("role") == "user"]
        prompt = "\n\n".join(system_parts + user_parts)

        resp = _get_http_client().post(
            f"{self._base_url}/api/generate",
            json={
                "model": used_model,
                "prompt": prompt,
                "stream": False,
            },
            timeout=120.0,  # Qwen3 reasoning can take 60-90s on CPU
        )
        resp.raise_for_status()
        raw = resp.json().get("response", "")
        # Strip Qwen3 <think>...</think> reasoning preamble
        raw = _re.sub(r"<think>.*?</think>", "", raw, flags=_re.DOTALL)
        match = _re.search(r"[{\[]", raw)
        return raw[match.start():].strip() if match else raw.strip()

    def name(self) -> str:
        return "ollama"


class LMStudioProvider(LLMProvider):
    def __init__(self, base_url: str = "http://localhost:1234/v1", model: str = "local-model"):
        self._base_url = base_url.rstrip("/")
        self._model = model

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        used_model = model or self._model
        resp = _get_http_client().post(
            f"{self._base_url}/chat/completions",
            json={
                "model": used_model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": max_tokens,
            },
            timeout=_LLM_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def name(self) -> str:
        return "lmstudio"


class VLLMProvider(LLMProvider):
    def __init__(self, base_url: str, model: str):
        self._base_url = base_url.rstrip("/")
        self._model = model

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        used_model = model or self._model
        resp = _get_http_client().post(
            f"{self._base_url}/chat/completions",
            json={
                "model": used_model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": max_tokens,
            },
            timeout=_LLM_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def name(self) -> str:
        return "vllm"


class AzureOpenAIProvider(LLMProvider):
    def __init__(self, base_url: str, api_key: str, deployment: str, api_version: str = "2024-02-01"):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._deployment = deployment
        self._api_version = api_version

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        endpoint = (
            f"{self._base_url}/openai/deployments/{self._deployment}"
            f"/chat/completions?api-version={self._api_version}"
        )
        resp = _get_http_client().post(
            endpoint,
            headers={
                "api-key": self._api_key,
                "Content-Type": "application/json",
            },
            json={
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": max_tokens,
            },
            timeout=_LLM_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def name(self) -> str:
        return "azure_openai"


class AWSBedrockProvider(LLMProvider):
    def __init__(self, model_id: str = "anthropic.claude-3-sonnet-20240229-v1:0", region: str = "us-east-1"):
        self._model_id = model_id
        self._region = region

    def complete(self, messages: list, model: str = "", max_tokens: int = 1024) -> str:
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise RuntimeError("boto3 is required for AWSBedrockProvider") from exc

        client = boto3.client("bedrock-runtime", region_name=self._region)
        system_msgs = [m["content"] for m in messages if m["role"] == "system"]
        user_msgs = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": user_msgs,
            "temperature": 0.3,
        }
        if system_msgs:
            body["system"] = " ".join(system_msgs)

        response = client.invoke_model(
            modelId=model or self._model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )
        result = json.loads(response["body"].read())
        return result["content"][0]["text"]

    def name(self) -> str:
        return "aws_bedrock"


PROVIDER_REGISTRY: dict = {
    "openrouter": OpenRouterProvider,
    "ollama": OllamaProvider,
    "lmstudio": LMStudioProvider,
    "vllm": VLLMProvider,
    "azure_openai": AzureOpenAIProvider,
    "aws_bedrock": AWSBedrockProvider,
}


def _build_provider_from_config(app_config: dict) -> LLMProvider:
    provider_name = (app_config.get("LLM_PROVIDER") or "ollama").lower()
    api_key = app_config.get("GROQ_API_KEY") or ""
    model = app_config.get("GROQ_MODEL") or "openrouter/free"
    base_url = app_config.get("LLM_BASE_URL") or "https://openrouter.ai/api/v1/chat/completions"

    if provider_name == "ollama":
        ollama_url = app_config.get("OLLAMA_URL", "http://127.0.0.1:11434")
        ollama_model = app_config.get("OLLAMA_MODEL", "qwen3:8b")
        return OllamaProvider(base_url=ollama_url, model=ollama_model)
    elif provider_name == "openrouter":
        return OpenRouterProvider(api_key=api_key, base_url=base_url, model=model)
    elif provider_name == "lmstudio":
        return LMStudioProvider(base_url=base_url)
    elif provider_name == "vllm":
        return VLLMProvider(base_url=base_url, model=model)
    elif provider_name == "azure_openai":
        deployment = app_config.get("AZURE_DEPLOYMENT", "gpt-4o")
        api_version = app_config.get("AZURE_API_VERSION", "2024-02-01")
        return AzureOpenAIProvider(base_url=base_url, api_key=api_key, deployment=deployment, api_version=api_version)
    elif provider_name == "aws_bedrock":
        bedrock_model = app_config.get("BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0")
        region = app_config.get("AWS_REGION", "us-east-1")
        return AWSBedrockProvider(model_id=bedrock_model, region=region)
    else:
        logger.warning(
            "Unknown LLM_PROVIDER '%s' -- falling back to Ollama (qwen3:8b)", provider_name
        )
        ollama_url = app_config.get("OLLAMA_URL", "http://127.0.0.1:11434")
        ollama_model = app_config.get("OLLAMA_MODEL", "qwen3:8b")
        return OllamaProvider(base_url=ollama_url, model=ollama_model)


# Prompt builder

_SYSTEM_PROMPT = """\
You are TelCortex AI, an enterprise telecom intelligence system. \
You receive structured analytics from a real-time CDR batch analysis and must produce \
a concise, actionable executive decision report in JSON format.

Respond ONLY with valid JSON matching this exact schema:
{
  "executive_summary": "<2-3 sentence overview>",
  "root_causes": ["<cause 1>", "<cause 2>"],
  "business_impact": "<concise business impact paragraph>",
  "revenue_risk": {
    "fraud_exposure_inr": 0,
    "leakage_exposure_inr": 0,
    "churn_arpu_at_risk_inr": 0,
    "sla_penalty_risk_inr": 0,
    "total_at_risk_inr": 0
  },
  "customer_impact": {
    "affected_subscribers": 0,
    "high_value_at_risk": 0,
    "churn_risk_high": 0,
    "cx_score_avg": 0
  },
  "recommended_actions": [
    {"priority": 1, "action": "...", "owner": "...", "timeline": "..."}
  ],
  "priority_matrix": {
    "critical": [],
    "high": [],
    "medium": [],
    "low": []
  },
  "executive_actions": ["..."],
  "ai_confidence_score": 0.8,
  "priority": "high"
}
"""


def _build_user_prompt(findings: dict) -> str:
    total = findings.get("total_cdrs_processed", 0)
    high_risk = findings.get("high_risk_subscribers", 0)
    fraud = findings.get("fraud_cases", 0)
    leakage = findings.get("revenue_leakage_events", 0)
    network = findings.get("network_incidents", 0)
    qos = findings.get("qos_violations", 0)
    cx = findings.get("cx_incidents", 0)
    churn_high = findings.get("churn_risk_high_count", 0)
    affected = findings.get("affected_customers", 0)
    revenue_at_risk = findings.get("estimated_revenue_at_risk", 0)
    severity = findings.get("severity_breakdown", {})
    critical_findings = findings.get("critical_findings", [])
    top_actions = findings.get("top_recommended_actions", [])
    agent_summaries = findings.get("agent_summaries", {})

    cf_text = "\n".join(
        f"  [{item['agent'].upper()}] (risk {item['risk_score']:.0f}): {item['finding']}"
        for item in critical_findings[:8]
    ) or "  None"

    agent_text = "\n".join(
        f"  {agent}: total={s.get('total',0)}, high_risk={s.get('high_risk',0)}, "
        f"critical={s.get('critical',0)}, avg_risk={s.get('avg_risk',0):.1f}"
        for agent, s in agent_summaries.items()
    ) or "  None"

    actions_text = "\n".join(f"  - {a}" for a in top_actions[:5]) or "  None"

    return (
        f"Batch analysis complete. Generate an executive decision report.\n\n"
        f"=== BATCH METRICS ===\n"
        f"CDRs Processed         : {total}\n"
        f"High-Risk Subscribers  : {high_risk}\n"
        f"Severity Breakdown     : Critical={severity.get('critical',0)}, "
        f"High={severity.get('high',0)}, Medium={severity.get('medium',0)}, "
        f"Low={severity.get('low',0)}\n"
        f"Estimated Revenue Risk : Rs {revenue_at_risk:,.2f}\n\n"
        f"=== AGENT FINDINGS ===\n"
        f"Fraud Detection        : {fraud} cases flagged\n"
        f"Revenue Leakage        : {leakage} events detected\n"
        f"Network Anomalies      : {network} incidents\n"
        f"QoS Violations         : {qos} violations\n"
        f"Customer Experience    : {cx} at-risk sessions, {churn_high} high churn-risk\n"
        f"Affected Customers     : {affected}\n\n"
        f"=== PER-AGENT BREAKDOWN ===\n{agent_text}\n\n"
        f"=== CRITICAL FINDINGS (top {len(critical_findings)}) ===\n{cf_text}\n\n"
        f"=== RECOMMENDED ACTIONS FROM RULE ENGINE ===\n{actions_text}\n\n"
        f"Based on the above, produce the JSON executive decision report."
    )


# Cache helpers

def _cache_key(findings: dict) -> str:
    payload = json.dumps(findings, sort_keys=True, default=str)
    return hashlib.md5(payload.encode()).hexdigest()


def _cache_get(key: str) -> Optional[dict]:
    entry = _response_cache.get(key)
    if entry and time.time() < entry[1]:
        logger.info("[AI_ENGINE] Cache hit for findings hash %s", key[:8])
        return entry[0]
    return None


def _cache_set(key: str, value: dict) -> None:
    _response_cache[key] = (value, time.time() + _CACHE_TTL_SECONDS)
    expired = [k for k, (_, exp) in _response_cache.items() if time.time() > exp]
    for k in expired:
        _response_cache.pop(k, None)


# Main engine

class AIDecisionEngine:
    """
    Performs a single LLM call per batch to generate an executive decision report.
    """

    def __init__(self, provider: LLMProvider, demo_mode: bool = False):
        self._provider = provider
        self._demo_mode = demo_mode

    @classmethod
    def from_app_config(cls, app_config: dict) -> "AIDecisionEngine":
        demo_mode = bool(app_config.get("DEMO_MODE", False))
        provider = _build_provider_from_config(app_config)
        logger.info(
            "[AI_ENGINE] Initialised -- provider=%s demo_mode=%s",
            provider.name(), demo_mode,
        )
        return cls(provider=provider, demo_mode=demo_mode)

    def analyze(self, aggregated_findings: dict, force_demo: bool = False) -> dict:
        if self._demo_mode or force_demo:
            logger.info("[AI_ENGINE] Demo mode -- returning canned executive report")
            result = dict(_DEMO_EXECUTIVE_REPORT)
            result["batch_id"] = aggregated_findings.get("batch_id", "demo")
            result["total_cdrs_analyzed"] = aggregated_findings.get("total_cdrs_processed", 0)
            return result

        cache_key = _cache_key(aggregated_findings)
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(aggregated_findings)},
        ]

        result = self._call_with_retry(messages, aggregated_findings=aggregated_findings)
        result["batch_id"] = aggregated_findings.get("batch_id", "")
        result["total_cdrs_analyzed"] = aggregated_findings.get("total_cdrs_processed", 0)
        result["analysis_engine"] = self._provider.name()

        _cache_set(cache_key, result)
        return result

    def _call_with_retry(
        self, messages: list, max_attempts: int = 2, aggregated_findings: dict = None
    ) -> dict:
        """
        Make at most max_attempts LLM calls.
        On timeout/connection error, cap the backoff at 3s so the user doesn't wait forever.
        """
        last_exc: Optional[Exception] = None

        for attempt in range(max_attempts):
            if attempt > 0:
                wait = min(3, 2 ** attempt)
                logger.info("[AI_ENGINE] Retry %d/%d in %ds", attempt + 1, max_attempts, wait)
                time.sleep(wait)

            try:
                logger.info("[AI_ENGINE] LLM call attempt %d (provider=%s)", attempt + 1, self._provider.name())
                raw = self._provider.complete(messages, max_tokens=1200)
                result = json.loads(raw)
                result.setdefault("ai_confidence_score", 0.80)
                result.setdefault("priority", "medium")
                logger.info("[AI_ENGINE] LLM call succeeded on attempt %d", attempt + 1)
                return result

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response else 0
                logger.warning("[AI_ENGINE] HTTP %d on attempt %d", status, attempt + 1)
                if status == 429:
                    logger.info("[AI_ENGINE] 429 rate limit -- backing off 3s (capped)")
                    time.sleep(3)
                last_exc = exc

            except json.JSONDecodeError as exc:
                logger.warning("[AI_ENGINE] JSON decode error on attempt %d: %s", attempt + 1, exc)
                last_exc = exc

            except Exception as exc:
                logger.warning("[AI_ENGINE] Error on attempt %d: %s", attempt + 1, exc)
                last_exc = exc

        logger.error("[AI_ENGINE] All %d attempts failed -- returning rule-based fallback", max_attempts)
        return _rule_based_fallback_report(str(last_exc), aggregated_findings or {})


def _rule_based_fallback_report(error_reason: str = "", findings: dict = None) -> dict:
    """
    Build a populated rule-based executive summary from the aggregated findings.
    Avoids showing 'AI unavailable' language — the dashboard always gets real data.
    """
    f = findings or {}
    total = f.get("total_cdrs_processed", 0)
    fraud = f.get("fraud_cases", 0)
    leakage = f.get("revenue_leakage_events", 0)
    network = f.get("network_incidents", 0)
    qos = f.get("qos_violations", 0)
    cx = f.get("cx_incidents", 0)
    affected = f.get("affected_customers", 0)
    churn_high = f.get("churn_risk_high_count", 0)
    revenue_at_risk = f.get("estimated_revenue_at_risk", 0.0)
    severity = f.get("severity_breakdown", {})
    critical_count = severity.get("critical", 0)
    high_count = severity.get("high", 0)

    # Derive an overall priority from the severity breakdown
    if critical_count > 0:
        priority = "critical"
    elif high_count > 3 or fraud > 5:
        priority = "high"
    elif fraud > 0 or qos > 0 or leakage > 0:
        priority = "medium"
    else:
        priority = "low"

    summary_parts = []
    if total:
        summary_parts.append(f"{total} CDRs processed.")
    if fraud:
        summary_parts.append(f"{fraud} fraud cases detected.")
    if leakage:
        summary_parts.append(f"{leakage} revenue leakage events identified.")
    if qos:
        summary_parts.append(f"{qos} QoS violations recorded.")
    if cx:
        summary_parts.append(f"{cx} customer experience incidents flagged.")
    if network:
        summary_parts.append(f"{network} network anomalies detected.")
    if affected:
        summary_parts.append(f"{affected} customers impacted.")
    if churn_high:
        summary_parts.append(f"{churn_high} high-churn-risk subscribers identified.")
    if revenue_at_risk:
        summary_parts.append(f"Estimated revenue at risk: Rs {revenue_at_risk:,.0f}.")

    executive_summary = " ".join(summary_parts) if summary_parts else (
        "Rule-based batch analysis complete. Review agent findings for details."
    )

    root_causes = []
    if fraud:
        root_causes.append(f"Fraud detection flagged {fraud} suspicious CDR patterns")
    if leakage:
        root_causes.append(f"Revenue assurance identified {leakage} billing leakage events")
    if qos:
        root_causes.append(f"QoS monitor recorded {qos} SLA threshold violations")
    if network:
        root_causes.append(f"Network anomaly detection found {network} incidents")
    if not root_causes:
        root_causes.append("No critical issues detected in this batch")

    recommended_actions = []
    if critical_count or fraud:
        recommended_actions.append({
            "priority": 1,
            "action": "Review all critical and high-severity fraud alerts immediately",
            "owner": "NOC / Fraud Team",
            "timeline": "Immediate",
        })
    if leakage:
        recommended_actions.append({
            "priority": 2,
            "action": f"Investigate {leakage} revenue leakage events with Revenue Assurance",
            "owner": "Revenue Assurance",
            "timeline": "Same day",
        })
    if churn_high:
        recommended_actions.append({
            "priority": 3,
            "action": f"Launch retention outreach for {churn_high} high-churn-risk subscribers",
            "owner": "Customer Success",
            "timeline": "Within 24 hours",
        })
    if qos:
        recommended_actions.append({
            "priority": 4,
            "action": f"Escalate {qos} QoS violations to Network Engineering",
            "owner": "Network Operations",
            "timeline": "Within 4 hours",
        })
    if not recommended_actions:
        recommended_actions.append({
            "priority": 1,
            "action": "Continue standard monitoring — no critical issues in this batch",
            "owner": "NOC",
            "timeline": "Routine",
        })

    critical_findings = f.get("critical_findings", [])
    priority_matrix = {
        "critical": [c["finding"][:80] for c in critical_findings if c.get("risk_score", 0) >= 90][:3],
        "high":     [c["finding"][:80] for c in critical_findings if 70 <= c.get("risk_score", 0) < 90][:3],
        "medium":   [],
        "low":      [],
    }

    return {
        "executive_summary": executive_summary,
        "root_causes": root_causes,
        "business_impact": (
            f"Analysis of {total} CDRs complete. "
            f"{affected} customers impacted across {fraud + leakage + qos + network + cx} flagged events. "
            f"Estimated revenue exposure: Rs {revenue_at_risk:,.0f}. "
            f"Priority: {priority.upper()}."
        ),
        "revenue_risk": {
            "fraud_exposure_inr": int(revenue_at_risk * 0.5) if fraud else 0,
            "leakage_exposure_inr": int(revenue_at_risk * 0.3) if leakage else 0,
            "churn_arpu_at_risk_inr": int(revenue_at_risk * 0.2) if churn_high else 0,
            "sla_penalty_risk_inr": 0,
            "total_at_risk_inr": int(revenue_at_risk),
        },
        "customer_impact": {
            "affected_subscribers": affected,
            "high_value_at_risk": churn_high,
            "churn_risk_high": churn_high,
            "cx_score_avg": 0,
        },
        "recommended_actions": recommended_actions,
        "priority_matrix": priority_matrix,
        "executive_actions": [
            f"Review {critical_count + high_count} high-priority alerts in the dashboard",
            "Verify revenue assurance findings with billing team",
        ],
        "ai_confidence_score": 0.65,
        "analysis_engine": "rule_based_fallback",
        "priority": priority,
    }