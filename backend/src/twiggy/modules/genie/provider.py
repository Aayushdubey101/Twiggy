"""LLM provider model resolution independent of domain logic.

Supports:
- ollama    (local dev default via OpenAI-compatible endpoint)
- gemini    (Google GenAI API via GEMINI_API_KEY)
- groq      (OpenAI-compatible endpoint via GROQ_API_KEY)
- openai    (OpenAI API via OPENAI_API_KEY)
- anthropic (Claude API via ANTHROPIC_API_KEY when anthropic SDK is installed)
"""

import os

from pydantic_ai.models import Model
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider

from twiggy.config import Settings, get_settings

SUPPORTED_PROVIDERS = {"ollama", "gemini", "groq", "openai", "anthropic"}


def resolve_model_name(settings: Settings | None = None) -> str:
    """Return the configured provider-prefixed model identifier."""
    cfg = settings or get_settings()
    provider = cfg.llm_provider.strip().lower()
    model = cfg.llm_model.strip()
    if model.startswith(f"{provider}:"):
        return model
    return f"{provider}:{model}"


def is_llm_configured(settings: Settings | None = None) -> bool:
    """Return True when the active LLM provider has the required configuration."""
    cfg = settings or get_settings()
    provider = cfg.llm_provider.strip().lower()
    if provider == "ollama":
        return bool(cfg.ollama_base_url.strip() and cfg.llm_model.strip())
    if provider == "gemini":
        return bool(cfg.gemini_api_key.strip())
    if provider == "groq":
        return bool(cfg.groq_api_key.strip())
    if provider == "openai":
        return bool(cfg.openai_api_key.strip())
    if provider == "anthropic":
        return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
    return False


def build_fallback_model() -> Model | None:
    """Return an optional backup Model when LLM_FALLBACK_PROVIDER is configured."""
    cfg_base = get_settings()
    fallback_provider = (
        (cfg_base.llm_fallback_provider or os.getenv("LLM_FALLBACK_PROVIDER", "")).strip().lower()
    )
    fallback_model = (
        cfg_base.llm_fallback_model or os.getenv("LLM_FALLBACK_MODEL", "")
    ).strip()
    if not fallback_provider or not fallback_model or fallback_provider not in SUPPORTED_PROVIDERS:
        return None
    cfg = cfg_base.model_copy(
        update={"llm_provider": fallback_provider, "llm_model": fallback_model}
    )
    if not is_llm_configured(cfg):
        return None
    return build_model(cfg)


def build_fast_model(settings: Settings | None = None) -> Model:
    """Return lightweight model for simple intents when LLM_FAST_MODEL is configured."""
    cfg = settings or get_settings()
    fast_name = cfg.llm_fast_model.strip()
    if fast_name:
        return build_model(cfg.model_copy(update={"llm_model": fast_name}))
    return build_model(cfg)


def build_model(settings: Settings | None = None) -> Model:
    """Construct the Pydantic AI Model instance for the configured provider."""
    cfg = settings or get_settings()
    provider = cfg.llm_provider.strip().lower()
    model_name = cfg.llm_model.strip()
    if model_name.startswith(f"{provider}:"):
        model_name = model_name.split(":", 1)[1]

    if provider == "ollama":
        return OpenAIChatModel(
            model_name,
            provider=OpenAIProvider(
                base_url=cfg.ollama_base_url.strip(),
                api_key="ollama",
            ),
        )
    if provider == "gemini":
        # Guard against leftover local Ollama tag (e.g. 'qwen2.5:7b') on cloud deploy.
        resolved = model_name if model_name and ":" not in model_name else "gemini-2.5-flash"
        return GoogleModel(
            resolved,
            provider=GoogleProvider(api_key=cfg.gemini_api_key.strip()),
        )
    if provider == "groq":
        return OpenAIChatModel(
            model_name,
            provider=OpenAIProvider(
                base_url=cfg.groq_base_url.strip(),
                api_key=cfg.groq_api_key.strip(),
            ),
        )
    if provider == "openai":
        return OpenAIChatModel(
            model_name,
            provider=OpenAIProvider(api_key=cfg.openai_api_key.strip()),
        )
    if provider == "anthropic":
        api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic")
        try:
            from pydantic_ai.models.anthropic import AnthropicModel
            from pydantic_ai.providers.anthropic import AnthropicProvider
        except ImportError as exc:
            raise ValueError(
                "Anthropic SDK is not installed. Run `uv add anthropic` to enable Claude."
            ) from exc
        return AnthropicModel(model_name, provider=AnthropicProvider(api_key=api_key))
    supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
    raise ValueError(f"Unsupported LLM_PROVIDER '{provider}'. Expected one of: {supported}")
