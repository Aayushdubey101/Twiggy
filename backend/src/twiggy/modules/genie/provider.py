"""LLM provider model resolution and Smart LLM Router independent of domain logic.

Supports:
- ollama      (local dev default via OpenAI-compatible endpoint)
- gemini      (Google GenAI API via GEMINI_API_KEY)
- groq        (OpenAI-compatible endpoint via GROQ_API_KEY)
- nvidia      (NVIDIA NIM OpenAI-compatible endpoint via NVIDIA_API_KEY)
- openrouter  (OpenRouter OpenAI-compatible endpoint via OPENROUTER_API_KEY)
- openai      (OpenAI API via OPENAI_API_KEY)
- anthropic   (Claude API via ANTHROPIC_API_KEY when anthropic SDK is installed)
"""

import os
import time
from dataclasses import dataclass

from openai import AsyncOpenAI
from pydantic_ai.models import Model
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider

from twiggy.config import Settings, get_settings

SUPPORTED_PROVIDERS = {
    "ollama",
    "gemini",
    "groq",
    "nvidia",
    "openrouter",
    "openai",
    "anthropic",
}


@dataclass(frozen=True)
class RouterCandidate:
    """One provider:model slot in the Smart LLM Router chain."""

    provider: str
    model_name: str

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.model_name}"


# In-memory circuit breaker storing unix expiry timestamp per "provider:model".
_PROVIDER_COOLDOWNS: dict[str, float] = {}


def reset_router_cooldowns() -> None:
    """Clear all circuit-breaker cooldowns (useful in tests and ops)."""
    _PROVIDER_COOLDOWNS.clear()


def _default_model_for_provider(provider: str, cfg: Settings) -> str:
    if provider == "groq":
        return cfg.groq_model.strip() or "openai/gpt-oss-120b"
    if provider == "nvidia":
        return cfg.nvidia_model.strip() or "nvidia/nemotron-3-ultra-550b-a55b"
    if provider == "openrouter":
        return cfg.openrouter_model.strip() or "openrouter/free"
    if provider == "gemini":
        return "gemini-3.5-flash-lite"
    return cfg.llm_model.strip()


def _classify_cooldown_seconds(exc: Exception, cfg: Settings) -> int:
    """Return cooldown duration in seconds based on rate-limit vs transient failure."""
    text = f"{type(exc).__name__} {exc}".lower()
    if any(
        tok in text
        for tok in ("429", "quota", "rate limit", "rate_limit", "too many requests", "resource_exhausted")
    ):
        return max(1, int(cfg.llm_router_cooldown_429_seconds))
    return max(1, int(cfg.llm_router_cooldown_5xx_seconds))


def is_candidate_in_cooldown(key: str, *, now_ts: float | None = None) -> bool:
    """Return True when a provider:model candidate is currently cooling down."""
    now = now_ts if now_ts is not None else time.time()
    expiry = _PROVIDER_COOLDOWNS.get(key)
    if expiry is None:
        return False
    if now >= expiry:
        _PROVIDER_COOLDOWNS.pop(key, None)
        return False
    return True


def record_candidate_failure(
    key: str,
    exc: Exception,
    *,
    now_ts: float | None = None,
    settings: Settings | None = None,
) -> int:
    """Mark a candidate as cooling down after a failure and return cooldown seconds."""
    cfg = settings or get_settings()
    now = now_ts if now_ts is not None else time.time()
    cooldown = _classify_cooldown_seconds(exc, cfg)
    _PROVIDER_COOLDOWNS[key] = now + cooldown
    return cooldown


def record_candidate_success(key: str) -> None:
    """Clear any active cooldown after a successful call."""
    _PROVIDER_COOLDOWNS.pop(key, None)


def resolve_model_name(settings: Settings | None = None) -> str:
    """Return the configured provider-prefixed model identifier."""
    cfg = settings or get_settings()
    provider = cfg.llm_provider.strip().lower()
    model = cfg.llm_model.strip()
    if model.startswith(f"{provider}:"):
        return model
    return f"{provider}:{model}"


def is_llm_configured(settings: Settings | None = None) -> bool:
    """Return True when the active LLM provider or any router candidate is configured."""
    cfg = settings or get_settings()
    if _is_single_provider_configured(cfg):
        return True
    if cfg.llm_router_chain.strip():
        return bool(parse_router_chain(cfg))
    return False


def _is_single_provider_configured(cfg: Settings) -> bool:
    provider = cfg.llm_provider.strip().lower()
    if provider == "ollama":
        return bool(cfg.ollama_base_url.strip() and cfg.llm_model.strip())
    if provider == "gemini":
        return bool(cfg.gemini_api_key.strip())
    if provider == "groq":
        return bool(cfg.groq_api_key.strip())
    if provider == "nvidia":
        return bool(cfg.nvidia_api_key.strip())
    if provider == "openrouter":
        return bool(cfg.openrouter_api_key.strip())
    if provider == "openai":
        return bool(cfg.openai_api_key.strip())
    if provider == "anthropic":
        return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
    return False


def parse_router_chain(settings: Settings | None = None) -> list[RouterCandidate]:
    """Parse LLM_ROUTER_CHAIN (or primary + fallback) into configured unique candidates."""
    cfg = settings or get_settings()
    raw_entries: list[str] = []
    if cfg.llm_router_chain.strip():
        raw_entries = [part.strip() for part in cfg.llm_router_chain.split(",") if part.strip()]
    else:
        primary_provider = cfg.llm_provider.strip().lower()
        primary_model = cfg.llm_model.strip()
        if primary_model.startswith(f"{primary_provider}:"):
            primary_model = primary_model.split(":", 1)[1]
        if primary_provider and primary_model:
            raw_entries.append(f"{primary_provider}:{primary_model}")
        fb_provider = (
            (cfg.llm_fallback_provider or os.getenv("LLM_FALLBACK_PROVIDER", "")).strip().lower()
        )
        fb_model = (cfg.llm_fallback_model or os.getenv("LLM_FALLBACK_MODEL", "")).strip()
        if fb_provider and fb_model:
            raw_entries.append(f"{fb_provider}:{fb_model}")

    candidates: list[RouterCandidate] = []
    seen: set[str] = set()
    for entry in raw_entries:
        if ":" in entry:
            provider, model_name = entry.split(":", 1)
        else:
            provider, model_name = entry, _default_model_for_provider(entry.strip().lower(), cfg)
        provider = provider.strip().lower()
        model_name = model_name.strip() or _default_model_for_provider(provider, cfg)
        if provider not in SUPPORTED_PROVIDERS or not model_name:
            continue
        candidate = RouterCandidate(provider=provider, model_name=model_name)
        if candidate.key in seen:
            continue
        probe = cfg.model_copy(update={"llm_provider": provider, "llm_model": model_name})
        if not _is_single_provider_configured(probe):
            continue
        seen.add(candidate.key)
        candidates.append(candidate)
    return candidates


def select_router_candidates(
    settings: Settings | None = None,
    *,
    fast_model_override: str | None = None,
    now_ts: float | None = None,
) -> list[RouterCandidate]:
    """Return healthy candidates in priority order (falls back to soonest expiry if all cooled)."""
    cfg = settings or get_settings()
    chain = parse_router_chain(cfg)
    if fast_model_override and chain:
        first = chain[0]
        fast_candidate = RouterCandidate(provider=first.provider, model_name=fast_model_override.strip())
        if fast_candidate.key != first.key:
            chain = [fast_candidate, *[c for c in chain if c.key != fast_candidate.key]]

    now = now_ts if now_ts is not None else time.time()
    healthy = [c for c in chain if not is_candidate_in_cooldown(c.key, now_ts=now)]
    if healthy:
        return healthy
    return sorted(chain, key=lambda c: _PROVIDER_COOLDOWNS.get(c.key, 0.0))


def build_model_for_candidate(candidate: RouterCandidate, settings: Settings | None = None) -> Model:
    """Build a Pydantic AI Model instance for a specific router candidate."""
    cfg = settings or get_settings()
    return build_model(
        cfg.model_copy(update={"llm_provider": candidate.provider, "llm_model": candidate.model_name})
    )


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
    if not _is_single_provider_configured(cfg):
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
        resolved = model_name if model_name and ":" not in model_name else "gemini-3.5-flash-lite"
        return GoogleModel(
            resolved,
            provider=GoogleProvider(api_key=cfg.gemini_api_key.strip()),
        )
    if provider == "groq":
        return OpenAIChatModel(
            model_name or cfg.groq_model.strip() or "openai/gpt-oss-120b",
            provider=OpenAIProvider(
                openai_client=AsyncOpenAI(
                    base_url=cfg.groq_base_url.strip(),
                    api_key=cfg.groq_api_key.strip(),
                    max_retries=0,
                    timeout=25.0,
                )
            ),
        )
    if provider == "nvidia":
        return OpenAIChatModel(
            model_name or cfg.nvidia_model.strip() or "nvidia/nemotron-3-ultra-550b-a55b",
            provider=OpenAIProvider(
                openai_client=AsyncOpenAI(
                    base_url=cfg.nvidia_base_url.strip(),
                    api_key=cfg.nvidia_api_key.strip(),
                    max_retries=0,
                    timeout=30.0,
                )
            ),
        )
    if provider == "openrouter":
        return OpenAIChatModel(
            model_name or cfg.openrouter_model.strip() or "openrouter/free",
            provider=OpenAIProvider(
                openai_client=AsyncOpenAI(
                    base_url=cfg.openrouter_base_url.strip(),
                    api_key=cfg.openrouter_api_key.strip(),
                    max_retries=0,
                    timeout=25.0,
                )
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
