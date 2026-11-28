"""
Single place where chat models are created.

Models are configured as "provider:model" strings (CHAT_MODEL, UTILITY_MODEL):

  google_genai:gemini-2.5-flash        Gemini (default)
  mistralai:mistral-small-latest       Mistral   (pip install langchain-mistralai)
  groq:openai/gpt-oss-120b         Groq      (pip install langchain-groq)
  openai:<model>                       any OpenAI-compatible API, with LLM_BASE_URL
                                       (OpenRouter, Cerebras, GitHub Models, ...)
  ollama:qwen3:8b                      an Ollama server at OLLAMA_BASE_URL (no key;
                                       pip install langchain-ollama)

Keys: GEMENI_API_KEY, MISTRAL_API_KEY, GROQ_API_KEY, OPENAI_API_KEY (LLM_API_KEY
is a fallback for any non-Gemini provider). Chat models must support tool
calling (the agent calls `search_documents`). CHAT_MODELS lists extra models
users may pick in the UI; `chat_model_options()` describes them.

- Gemini uses api_version="v1beta": function calling and JSON mode are not
  available on the v1 API.
- Optional client-side rate limiting per model (LLM_RPM_LIMITS, e.g.
  "gemini-2.5-flash=10,gemini-2.5-flash-lite=15"), so free-tier per-minute
  limits are respected instead of failing with 429 errors. One limiter is
  shared by every client of the same model.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings

GEMINI_PROVIDER = "google_genai"
OLLAMA_PROVIDER = "ollama"


def parse_model_spec(spec: str) -> tuple[str, str]:
    """'groq:llama-3.3-70b' -> ('groq', 'llama-3.3-70b'); a bare name means Gemini."""
    provider, sep, model = spec.partition(":")
    if not sep:
        return GEMINI_PROVIDER, spec
    return provider.strip(), model.strip()


@lru_cache
def _rate_limiter(model: str) -> Optional[InMemoryRateLimiter]:
    rpm = settings.llm_rpm_limits.get(model)
    if not rpm or rpm <= 0:
        return None
    return InMemoryRateLimiter(
        requests_per_second=rpm / 60,
        check_every_n_seconds=0.2,
        max_bucket_size=1,
    )


def make_gemini(model: str = "gemini-2.5-flash", temperature: float = 0.0) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=model,
        temperature=temperature,
        api_key=settings.GEMENI_API_KEY,
        api_version="v1beta",
        rate_limiter=_rate_limiter(model),
    )


PROVIDER_NAMES = {
    "google_genai": "Gemini",
    "mistralai": "Mistral",
    "groq": "Groq",
    "openai": "OpenAI-compatible",
    "ollama": "Ollama",
}


def provider_api_key(provider: str) -> str:
    specific = {
        GEMINI_PROVIDER: settings.GEMENI_API_KEY,
        "mistralai": settings.MISTRAL_API_KEY,
        "groq": settings.GROQ_API_KEY,
        "openai": settings.OPENAI_API_KEY,
    }.get(provider, "")
    if provider == GEMINI_PROVIDER:
        return specific
    return specific or settings.LLM_API_KEY


def provider_available(provider: str) -> bool:
    """A provider is usable once it has a key, or (Ollama) a server URL."""
    if provider == OLLAMA_PROVIDER:
        return bool(settings.OLLAMA_BASE_URL)
    return bool(provider_api_key(provider))


def make_chat_model(spec: str, temperature: float = 0.0) -> BaseChatModel:
    provider, model = parse_model_spec(spec)
    if provider == GEMINI_PROVIDER:
        return make_gemini(model, temperature)

    from langchain.chat_models import init_chat_model

    kwargs: dict = {"temperature": temperature, "rate_limiter": _rate_limiter(model)}
    if provider == OLLAMA_PROVIDER:
        # The model name may itself contain a colon (qwen3:8b): the spec is
        # split on the FIRST colon only. Ollama takes a URL, not a key.
        kwargs["base_url"] = settings.OLLAMA_BASE_URL
        return init_chat_model(model, model_provider=provider, **kwargs)
    api_key = provider_api_key(provider)
    if api_key:
        kwargs["api_key"] = api_key
    if provider == "openai" and settings.LLM_BASE_URL:
        kwargs["base_url"] = settings.LLM_BASE_URL
    return init_chat_model(model, model_provider=provider, **kwargs)


def model_label(spec: str) -> str:
    """'google_genai:gemini-2.5-flash' -> 'Gemini 2.5 Flash'."""
    _, model = parse_model_spec(spec)
    name = model.split("/")[-1]
    return " ".join(w if any(c.isdigit() for c in w[:1]) else w.capitalize() for w in name.replace("_", "-").split("-"))


def chat_model_specs() -> list[str]:
    specs = [settings.CHAT_MODEL]
    for spec in settings.CHAT_MODELS.split(","):
        spec = spec.strip()
        if spec and spec not in specs:
            specs.append(spec)
    return specs


def chat_model_options() -> list[dict]:
    """Models users may choose in the UI, with whether their key is configured."""
    options = []
    for spec in chat_model_specs():
        provider, _ = parse_model_spec(spec)
        options.append({
            "id": spec,
            "label": model_label(spec),
            "provider": PROVIDER_NAMES.get(provider, provider),
            "default": spec == settings.CHAT_MODEL,
            "available": provider_available(provider),
        })
    return options


def resolve_chat_model(requested: Optional[str]) -> str:
    """The model to answer with: the requested one if it is enabled and has a
    key, the default otherwise. Raises ValueError for unknown models."""
    if not requested:
        return settings.CHAT_MODEL
    if requested not in chat_model_specs():
        raise ValueError(f"Model {requested!r} is not enabled on this server")
    provider, _ = parse_model_spec(requested)
    if not provider_available(provider):
        what = "server URL" if provider == OLLAMA_PROVIDER else "API key"
        raise ValueError(f"No {what} configured for {PROVIDER_NAMES.get(provider, provider)}")
    return requested


def friendly_llm_error(exc: BaseException) -> str:
    """Short, user-facing explanation of a provider error (no secrets, no stack)."""
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    text = str(exc)
    if status == 404 or "model_not_found" in text or "does not exist" in text:
        return "The selected model is not available for this API key. Pick another model or update CHAT_MODELS."
    if status in (401, 403) or "API key" in text and ("invalid" in text.lower() or "Invalid" in text):
        return "The API key for the selected provider was rejected. Check the key in .env."
    if status == 429 or "RESOURCE_EXHAUSTED" in text or "rate limit" in text.lower():
        return "Rate limit or quota reached for this model. Try again later or pick another model."
    return "Generation failed. Please try again."
