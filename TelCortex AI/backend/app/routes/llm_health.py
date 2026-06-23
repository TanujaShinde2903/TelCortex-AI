"""

LLM Health Check Route

======================

GET /api/llm/health



Pings the configured LLM provider and returns availability status + latency.

Never returns HTTP 500 - all errors produce { "status": "unavailable" }.

"""



import logging

import time



from flask import Blueprint, current_app



logger = logging.getLogger(__name__)



llm_health_bp = Blueprint("llm_health", __name__)





@llm_health_bp.route("/health", methods=["GET"])

def llm_health():

    """

    Ping the active LLM provider and report health.



    Response:

        {

          "provider": "ollama",

          "model":    "qwen3:8b",

          "status":   "healthy" | "unavailable",

          "latency_ms": 123

        }

    """

    cfg = current_app.config

    provider_name = (cfg.get("LLM_PROVIDER") or "ollama").lower()

    model = cfg.get("OLLAMA_MODEL", "qwen3:8b") if provider_name == "ollama" else cfg.get("GROQ_MODEL", "openrouter/free")



    t_start = time.perf_counter()

    try:

        from app.services.llm.provider_factory import get_llm_provider

        provider = get_llm_provider(dict(cfg))

        # Minimal ping - just ask the model to say "ok"

        _ = provider.generate(

            system_prompt="You are a health check. Respond with exactly: ok",

            user_prompt="ping",

        )

        latency_ms = int((time.perf_counter() - t_start) * 1000)

        logger.info(

            "[LLM_HEALTH] provider=%s model=%s status=healthy latency_ms=%d",

            provider_name, model, latency_ms,

        )

        return {

            "provider": provider_name,

            "model": model,

            "status": "healthy",

            "latency_ms": latency_ms,

        }

    except Exception as exc:

        latency_ms = int((time.perf_counter() - t_start) * 1000)

        logger.warning(

            "[LLM_HEALTH] provider=%s model=%s status=unavailable latency_ms=%d error=%s",

            provider_name, model, latency_ms, exc,

        )

        return {

            "provider": provider_name,

            "model": model,

            "status": "unavailable",

            "latency_ms": latency_ms,

            "error": str(exc)[:200],

        }

