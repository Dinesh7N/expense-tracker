from app.services.llm_client import LLMClient


def test_openrouter_uses_openai_compatible_chat_api(monkeypatch):
    captured = {}

    class Message:
        content = '{"Amazon": "Shopping"}'

    class Choice:
        message = Message()

    class CompletionResponse:
        choices = [Choice()]

    class Completions:
        @staticmethod
        def create(**kwargs):
            captured["completion"] = kwargs
            return CompletionResponse()

    class Chat:
        completions = Completions()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["client"] = kwargs
            self.chat = Chat()

    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-4o-mini")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr("openai.OpenAI", FakeOpenAI)

    mapping = LLMClient().categorize(["Amazon"], ["Shopping", "Dining"])

    assert mapping == {"Amazon": "Shopping"}
    assert captured["client"] == {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "test-openrouter-key",
        "timeout": 30.0,
    }
    assert captured["completion"]["model"] == "openai/gpt-4o-mini"
    assert captured["completion"]["messages"][0]["role"] == "user"
