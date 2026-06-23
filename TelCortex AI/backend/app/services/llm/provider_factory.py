"""

LLM Provider Factory

====================

Returns the configured LLM provider instance based on the LLM_PROVIDER

app config key.  Defaults to OllamaProvider when not specified.

"""



import logging



from app.services.llm.base_provider import LLMProvider

from app.services.llm.ollama_provider import OllamaProvider



logger = logging.getLogger(__name__)





def get_llm_provider(app_config: dict) -> LLMProvider:

    """

    Instantiate and return the LLM provider specified in app_config.



    Supported values for LLM_PROVIDER:

        ollama      - Local Ollama server (default)

        openrouter  - OpenRouter cloud API (kept for fallback / legacy use)



    Falls back to OllamaProvider for any unknown value.

    """

    provider_name = (app_config.get("LLM_PROVIDER") or "ollama").lower().strip()



    if provider_name == "ollama":

        url = app_config.get("OLLAMA_URL", "http://127.0.0.1:11434")

        model = app_config.get("OLLAMA_MODEL", "qwen3:8b")

        logger.info("[LLM_FACTORY] provider=ollama url=%s model=%s", url, model)

        return OllamaProvider(url=url, model=model)



    if provider_name == "openrouter":

        # Lazy import to avoid pulling in the old engine as a hard dependency

        from app.services.ai_decision_engine import OpenRouterProvider

        api_key = app_config.get("GROQ_API_KEY", "")

        base_url = app_config.get("LLM_BASE_URL", "https://openrouter.ai/api/v1/chat/completions")

        model = app_config.get("GROQ_MODEL", "openrouter/free")

        logger.info("[LLM_FACTORY] provider=openrouter model=%s", model)

        # Wrap OpenRouterProvider so it exposes the generate() interface

        return _OpenRouterAdapter(api_key=api_key, base_url=base_url, model=model)



    logger.warning(

        "[LLM_FACTORY] Unknown LLM_PROVIDER '%s' - falling back to Ollama", provider_name

    )

    url = app_config.get("OLLAMA_URL", "http://127.0.0.1:11434")

    model = app_config.get("OLLAMA_MODEL", "qwen3:8b")

    return OllamaProvider(url=url, model=model)





class _OpenRouterAdapter(LLMProvider):

    """

    Thin adapter that wraps the OpenRouterProvider (chat-completions style)

    behind the generate(system_prompt, user_prompt) interface so it can be

    swapped in transparently without changing callers.

    """



    def __init__(self, api_key: str, base_url: str, model: str):

        self._api_key = api_key

        self._base_url = base_url

        self._model = model



    def generate(self, system_prompt: str, user_prompt: str) -> str:

        from app.services.ai_decision_engine import OpenRouterProvider

        provider = OpenRouterProvider(

            api_key=self._api_key,

            base_url=self._base_url,

            model=self._model,

        )

        messages = [

            {"role": "system", "content": system_prompt},

            {"role": "user", "content": user_prompt},

        ]

        return provider.complete(messages)



    def name(self) -> str:

        return "openrouter"

