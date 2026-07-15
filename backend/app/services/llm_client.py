import json
import os
from json import JSONDecodeError


class LLMClient:
    def __init__(self) -> None:
        self.provider = os.getenv("LLM_PROVIDER", "").strip().lower()
        self.model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

    def is_enabled(self) -> bool:
        return self.provider in {"openai", "anthropic", "ollama", "openrouter"}

    def _api_key(self, *fallback_env_vars: str) -> str | None:
        if api_key := os.getenv("LLM_API_KEY"):
            return api_key
        for env_var in fallback_env_vars:
            if api_key := os.getenv(env_var):
                return api_key
        return None

    def categorize(self, merchants: list[str], categories: list[str]) -> dict[str, str]:
        if not merchants:
            return {}
        try:
            if self.provider == "anthropic":
                return self._call_anthropic(merchants, categories)
            if self.provider == "ollama":
                return self._call_openai(
                    merchants,
                    categories,
                    base_url="http://localhost:11434/v1",
                    api_key="ollama",
                )
            if self.provider == "openai":
                return self._call_openai(merchants, categories)
            if self.provider == "openrouter":
                return self._call_openrouter(merchants, categories)
        except Exception:
            return {}
        return {}

    def _parse_mapping(self, text: str) -> dict[str, str]:
        try:
            mapping = json.loads(text)
        except JSONDecodeError:
            return {}
        if not isinstance(mapping, dict):
            return {}
        return {
            str(merchant): str(category)
            for merchant, category in mapping.items()
            if isinstance(merchant, str) and isinstance(category, str)
        }

    def _prompt(self, merchants: list[str], categories: list[str]) -> str:
        return (
            "Return a JSON object mapping each merchant to exactly one category from this list: "
            f"{categories}. Merchants: {merchants}."
        )

    def _call_openai(
        self,
        merchants: list[str],
        categories: list[str],
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> dict[str, str]:
        from openai import OpenAI

        client = OpenAI(
            base_url=base_url,
            api_key=api_key or self._api_key("OPENAI_API_KEY"),
            timeout=self.timeout,
        )
        response = client.responses.create(
            model=self.model,
            input=self._prompt(merchants, categories),
        )
        return self._parse_mapping(response.output_text)

    def _call_openrouter(self, merchants: list[str], categories: list[str]) -> dict[str, str]:
        from openai import OpenAI

        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=self._api_key("OPENROUTER_API_KEY"),
            timeout=self.timeout,
        )
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": self._prompt(merchants, categories)}],
        )
        message = response.choices[0].message
        content = message.content if message else ""
        if isinstance(content, list):
            content = "".join(
                str(item.get("text", "")) if isinstance(item, dict) else str(item)
                for item in content
            )
        return self._parse_mapping(str(content or ""))

    def _call_anthropic(self, merchants: list[str], categories: list[str]) -> dict[str, str]:
        from anthropic import Anthropic

        client = Anthropic(api_key=self._api_key("ANTHROPIC_API_KEY"), timeout=self.timeout)
        response = client.messages.create(
            model=self.model,
            max_tokens=1024,
            messages=[{"role": "user", "content": self._prompt(merchants, categories)}],
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )
        return self._parse_mapping(text)
