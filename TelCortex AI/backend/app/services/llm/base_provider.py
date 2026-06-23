"""Abstract base class for all LLM providers."""


class LLMProvider:
    """Minimal interface all LLM providers must implement."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Send prompts to the LLM and return the raw text response."""
        raise NotImplementedError

    def name(self) -> str:
        return self.__class__.__name__
