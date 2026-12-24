"""Unit tests for the multi-provider Smart LLM Router and circuit breaker."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from pydantic_ai.models.openai import OpenAIChatModel

from twiggy.config import Settings
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.modules.genie.provider import (
    SUPPORTED_PROVIDERS,
    RouterCandidate,
    build_model,
    build_model_for_candidate,
    is_candidate_in_cooldown,
    is_llm_configured,
    parse_router_chain,
    record_candidate_failure,
    record_candidate_success,
    reset_router_cooldowns,
    select_router_candidates,
)


@pytest.fixture(autouse=True)
def _clean_cooldowns():
    reset_router_cooldowns()
    yield
    reset_router_cooldowns()


def _make_settings(**overrides) -> Settings:
    defaults = {
        "llm_provider": "gemini",
        "llm_model": "gemini-3.5-flash-lite",
        "llm_fast_model": "",
        "llm_fallback_provider": "",
        "llm_fallback_model": "",
        "llm_router_chain": "",
        "llm_router_cooldown_429_seconds": 60,
        "llm_router_cooldown_5xx_seconds": 30,
        "gemini_api_key": "",
        "groq_api_key": "",
        "nvidia_api_key": "",
        "openrouter_api_key": "",
        "openai_api_key": "",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_supported_providers_includes_nvidia_and_openrouter():
    assert "nvidia" in SUPPORTED_PROVIDERS
    assert "openrouter" in SUPPORTED_PROVIDERS


def test_is_llm_configured_for_nvidia_openrouter_and_router_chain():
    s_nv = _make_settings(llm_provider="nvidia", llm_model="nvidia/nemotron-3-ultra-550b-a55b")
    assert is_llm_configured(s_nv) is False
    assert is_llm_configured(s_nv.model_copy(update={"nvidia_api_key": "nvapi-test"})) is True

    s_or = _make_settings(llm_provider="openrouter", llm_model="openrouter/free")
    assert is_llm_configured(s_or) is False
    assert is_llm_configured(s_or.model_copy(update={"openrouter_api_key": "sk-or-test"})) is True

    # Primary Gemini missing key, but router chain has Groq configured -> still True.
    s_chain = _make_settings(
        llm_provider="gemini",
        gemini_api_key="",
        groq_api_key="gsk-test",
        llm_router_chain="gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b",
    )
    assert is_llm_configured(s_chain) is True


def test_build_model_supports_nvidia_and_openrouter():
    s_nv = _make_settings(
        llm_provider="nvidia",
        llm_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_api_key="nvapi-test",
    )
    m_nv = build_model(s_nv)
    assert isinstance(m_nv, OpenAIChatModel)

    s_or = _make_settings(
        llm_provider="openrouter",
        llm_model="openrouter/free",
        openrouter_api_key="sk-or-test",
    )
    m_or = build_model(s_or)
    assert isinstance(m_or, OpenAIChatModel)

    cand = RouterCandidate(provider="openrouter", model_name="openrouter/free")
    assert isinstance(build_model_for_candidate(cand, s_or), OpenAIChatModel)


def test_parse_router_chain_filters_unconfigured_unsupported_and_duplicates():
    cfg = _make_settings(
        gemini_api_key="g-key",
        groq_api_key="q-key",
        nvidia_api_key="",
        openrouter_api_key="or-key",
        llm_router_chain=(
            "gemini:gemini-3.5-flash-lite,"
            "unknown:foo,"
            "nvidia:nvidia/nemotron-3-ultra-550b-a55b,"
            "groq:openai/gpt-oss-120b,"
            "gemini:gemini-3.5-flash-lite,"
            "openrouter"
        ),
    )
    chain = parse_router_chain(cfg)
    assert [c.key for c in chain] == [
        "gemini:gemini-3.5-flash-lite",
        "groq:openai/gpt-oss-120b",
        "openrouter:openrouter/free",
    ]


def test_parse_router_chain_uses_legacy_primary_and_fallback_when_chain_empty():
    cfg = _make_settings(
        llm_provider="gemini",
        llm_model="gemini-3.5-flash-lite",
        llm_fallback_provider="groq",
        llm_fallback_model="openai/gpt-oss-120b",
        gemini_api_key="g-key",
        groq_api_key="q-key",
        llm_router_chain="",
    )
    chain = parse_router_chain(cfg)
    assert [c.key for c in chain] == [
        "gemini:gemini-3.5-flash-lite",
        "groq:openai/gpt-oss-120b",
    ]


def test_circuit_breaker_cooldown_429_vs_503_and_recovery():
    cfg = _make_settings(
        gemini_api_key="g-key",
        groq_api_key="q-key",
        openrouter_api_key="or-key",
        llm_router_chain="gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b,openrouter:openrouter/free",
    )
    t0 = 1_000_000.0
    cd_429 = record_candidate_failure(
        "gemini:gemini-3.5-flash-lite", RuntimeError("HTTP 429 quota exceeded"), now_ts=t0, settings=cfg
    )
    cd_503 = record_candidate_failure(
        "groq:openai/gpt-oss-120b", RuntimeError("HTTP 503 Service Unavailable"), now_ts=t0, settings=cfg
    )
    assert cd_429 == 60
    assert cd_503 == 30
    assert is_candidate_in_cooldown("gemini:gemini-3.5-flash-lite", now_ts=t0 + 10) is True
    assert is_candidate_in_cooldown("groq:openai/gpt-oss-120b", now_ts=t0 + 10) is True

    # Only OpenRouter is healthy at t0 + 10
    selected = select_router_candidates(cfg, now_ts=t0 + 10)
    assert [c.key for c in selected] == ["openrouter:openrouter/free"]

    # Groq recovers after 30s; Gemini still cooling down
    selected_35 = select_router_candidates(cfg, now_ts=t0 + 35)
    assert [c.key for c in selected_35] == [
        "groq:openai/gpt-oss-120b",
        "openrouter:openrouter/free",
    ]

    # Success clears Gemini cooldown immediately
    record_candidate_success("gemini:gemini-3.5-flash-lite")
    selected_cleared = select_router_candidates(cfg, now_ts=t0 + 35)
    assert selected_cleared[0].key == "gemini:gemini-3.5-flash-lite"


def test_select_router_candidates_falls_back_to_soonest_expiry_when_all_cooled():
    cfg = _make_settings(
        gemini_api_key="g-key",
        groq_api_key="q-key",
        llm_router_chain="gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b",
    )
    t0 = 2_000_000.0
    record_candidate_failure("gemini:gemini-3.5-flash-lite", RuntimeError("429"), now_ts=t0, settings=cfg)
    record_candidate_failure("groq:openai/gpt-oss-120b", RuntimeError("503"), now_ts=t0, settings=cfg)
    selected = select_router_candidates(cfg, now_ts=t0 + 5)
    assert [c.key for c in selected] == [
        "groq:openai/gpt-oss-120b",
        "gemini:gemini-3.5-flash-lite",
    ]


@pytest.mark.asyncio
async def test_run_genie_turn_falls_back_across_router_chain():
    from twiggy.modules.genie.agent import run_genie_turn

    cfg = _make_settings(
        gemini_api_key="g-key",
        groq_api_key="q-key",
        llm_router_chain="gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b",
    )
    fake_user = SimpleNamespace(
        id=uuid4(),
        full_name="Aayush",
        city="Prayagraj",
        address="Civil Lines",
        diet="veg",
        allergens=[],
        budget_paise=50000,
        favourite_dishes=[],
        usual_restaurants=[],
        latitude=None,
        longitude=None,
    )
    deps = GenieDeps(session=MagicMock(), user=fake_user)
    fake_cart = SimpleNamespace(item_count=0, subtotal_paise=0)

    call_count = {"n": 0}

    async def fake_run(prompt, deps, model):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("HTTP 429 quota exceeded")
        return SimpleNamespace(output="Hello from Groq fallback!")

    with (
        patch("twiggy.modules.genie.agent.get_settings", return_value=cfg),
        patch("twiggy.modules.genie.agent.is_llm_configured", return_value=True),
        patch("twiggy.modules.genie.agent.load_persisted_turns", new=AsyncMock(return_value=[])),
        patch("twiggy.modules.genie.agent.save_persisted_turn", new=AsyncMock()),
        patch("twiggy.modules.genie.agent.OrderService") as mock_order_svc,
        patch("twiggy.modules.genie.agent.CartService") as mock_cart_svc,
        patch("twiggy.modules.genie.agent.genie_agent.run", new=fake_run),
    ):
        mock_order_svc.return_value.list_orders = AsyncMock(return_value=[])
        mock_cart_svc.return_value.view_cart = AsyncMock(return_value=fake_cart)

        resp = await run_genie_turn(deps=deps, message="hi", conversation_id="router-test-1")

    assert call_count["n"] == 2
    assert "Groq fallback" in resp.reply
    assert is_candidate_in_cooldown("gemini:gemini-3.5-flash-lite") is True
    assert is_candidate_in_cooldown("groq:openai/gpt-oss-120b") is False
