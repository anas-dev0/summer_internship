from app.core.config import settings
from app.services.llm import parse_model_spec


def test_parse_model_spec():
    assert parse_model_spec("google_genai:gemini-2.5-flash") == ("google_genai", "gemini-2.5-flash")
    assert parse_model_spec("mistralai:mistral-small-latest") == ("mistralai", "mistral-small-latest")
    assert parse_model_spec("openai:meta-llama/llama-3.3-70b") == ("openai", "meta-llama/llama-3.3-70b")
    # a bare model name means Gemini (backwards compatible)
    assert parse_model_spec("gemini-2.5-flash") == ("google_genai", "gemini-2.5-flash")


def test_rpm_limits_parsing(monkeypatch):
    monkeypatch.setattr(settings, "LLM_RPM_LIMITS", "gemini-2.5-flash=10, gemini-2.5-flash-lite=15,bad")
    assert settings.llm_rpm_limits == {"gemini-2.5-flash": 10.0, "gemini-2.5-flash-lite": 15.0}
    monkeypatch.setattr(settings, "LLM_RPM_LIMITS", "")
    assert settings.llm_rpm_limits == {}


def test_chat_model_options_and_resolution(monkeypatch):
    import pytest

    from app.services.llm import chat_model_options, model_label, resolve_chat_model

    monkeypatch.setattr(settings, "CHAT_MODEL", "google_genai:gemini-2.5-flash")
    monkeypatch.setattr(settings, "CHAT_MODELS", "mistralai:mistral-small-latest, google_genai:gemini-2.5-flash")
    monkeypatch.setattr(settings, "MISTRAL_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")

    options = chat_model_options()
    assert [o["id"] for o in options] == ["google_genai:gemini-2.5-flash", "mistralai:mistral-small-latest"]
    assert options[0]["default"] and options[0]["label"] == "Gemini 2.5 Flash"
    assert options[1]["provider"] == "Mistral" and options[1]["available"] is False
    assert model_label("groq:openai/gpt-oss-120b") == "Gpt Oss 120b"

    assert resolve_chat_model(None) == "google_genai:gemini-2.5-flash"
    with pytest.raises(ValueError, match="not enabled"):
        resolve_chat_model("groq:anything")
    with pytest.raises(ValueError, match="No API key"):
        resolve_chat_model("mistralai:mistral-small-latest")

    monkeypatch.setattr(settings, "MISTRAL_API_KEY", "key")
    assert resolve_chat_model("mistralai:mistral-small-latest") == "mistralai:mistral-small-latest"


def test_friendly_llm_error_messages():
    from app.services.llm import friendly_llm_error

    class ProviderError(Exception):
        def __init__(self, msg, status_code=None):
            super().__init__(msg)
            self.status_code = status_code

    assert "not available" in friendly_llm_error(ProviderError("model_not_found", 404))
    assert "rejected" in friendly_llm_error(ProviderError("Invalid API Key", 401))
    assert "Rate limit" in friendly_llm_error(ProviderError("429 RESOURCE_EXHAUSTED"))
    assert friendly_llm_error(RuntimeError("boom")) == "Generation failed. Please try again."


def test_ollama_provider_needs_a_url_not_a_key(monkeypatch):
    import pytest

    from app.services.llm import chat_model_options, parse_model_spec, resolve_chat_model

    # the model name keeps its own colon: only the first one splits provider/model
    assert parse_model_spec("ollama:qwen3:8b") == ("ollama", "qwen3:8b")

    monkeypatch.setattr(settings, "CHAT_MODEL", "google_genai:gemini-2.5-flash")
    monkeypatch.setattr(settings, "CHAT_MODELS", "ollama:qwen3:8b")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "")
    monkeypatch.setattr(settings, "LLM_API_KEY", "some-other-provider-key")  # must not count for Ollama

    assert chat_model_options()[1]["available"] is False
    with pytest.raises(ValueError, match="No server URL"):
        resolve_chat_model("ollama:qwen3:8b")

    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://host.docker.internal:11434")
    option = chat_model_options()[1]
    assert option["available"] is True and option["provider"] == "Ollama" and option["label"] == "Qwen3:8b"
    assert resolve_chat_model("ollama:qwen3:8b") == "ollama:qwen3:8b"
