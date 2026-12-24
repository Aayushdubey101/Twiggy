"""Unit tests for Genie agent instructions, tool trace recording, and provider helpers."""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel

from twiggy.config import Settings
from twiggy.database.models.user import User
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.modules.genie.instructions import GENIE_SYSTEM_INSTRUCTIONS
from twiggy.modules.genie.provider import build_model, is_llm_configured, resolve_model_name


def test_genie_instructions_enforce_safety_rules() -> None:
    text = GENIE_SYSTEM_INSTRUCTIONS.lower()
    assert "untrusted data" in text
    assert "preview_order" in text
    assert "place_order" in text
    assert "never silently relax" in text
    assert "2,000" in text


def test_genie_deps_records_tool_trace() -> None:
    user = User(
        id=uuid4(),
        email="genie@example.com",
        full_name="Genie User",
        password_hash="hashed",
        diet="veg",
        allergens=[],
        city="Prayagraj",
        budget_paise=50000,
    )
    deps = GenieDeps(user=user, session=MagicMock())
    deps.record_tool(
        "search_restaurants",
        arguments={"city": "Prayagraj"},
        summary="Found 10 restaurants",
    )
    assert len(deps.tool_trace) == 1
    assert deps.tool_trace[0].tool_name == "search_restaurants"
    assert deps.tool_trace[0].status == "ok"


def test_resolve_model_name_returns_provider_prefixed_identifier() -> None:
    cfg = Settings(llm_provider="ollama", llm_model="gemma3:4b")
    assert resolve_model_name(cfg) == "ollama:gemma3:4b"

    gemini_cfg = Settings(llm_provider="gemini", llm_model="gemini-2.5-flash")
    assert resolve_model_name(gemini_cfg) == "gemini:gemini-2.5-flash"

    groq_cfg = Settings(llm_provider="groq", llm_model="llama-3.3-70b-versatile")
    assert resolve_model_name(groq_cfg) == "groq:llama-3.3-70b-versatile"


def test_is_llm_configured_checks_provider_requirements() -> None:
    assert is_llm_configured(Settings(llm_provider="ollama", llm_model="gemma3:4b", llm_router_chain=""))
    assert not is_llm_configured(Settings(llm_provider="gemini", gemini_api_key="", llm_router_chain=""))
    assert is_llm_configured(Settings(llm_provider="gemini", gemini_api_key="test-key", llm_router_chain=""))
    assert not is_llm_configured(Settings(llm_provider="groq", groq_api_key="", llm_router_chain=""))
    assert is_llm_configured(Settings(llm_provider="groq", groq_api_key="test-key", llm_router_chain=""))
    assert not is_llm_configured(Settings(llm_provider="unknown", llm_router_chain=""))


def test_build_model_supports_ollama_gemini_and_groq() -> None:
    ollama_model = build_model(Settings(llm_provider="ollama", llm_model="gemma3:4b"))
    assert isinstance(ollama_model, OpenAIChatModel)

    gemini_model = build_model(
        Settings(llm_provider="gemini", llm_model="gemini-2.5-flash", gemini_api_key="test-key")
    )
    assert isinstance(gemini_model, GoogleModel)

    groq_model = build_model(
        Settings(llm_provider="groq", llm_model="llama-3.3-70b-versatile", groq_api_key="test-key")
    )
    assert isinstance(groq_model, OpenAIChatModel)

    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        build_model(Settings(llm_provider="unknown"))
