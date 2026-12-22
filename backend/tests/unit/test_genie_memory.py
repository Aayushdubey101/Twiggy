"""Unit tests for Genie session memory TTL expiration and token-budget summarization."""

from twiggy.modules.genie.agent import (
    _MAX_SUMMARY_CHARS,
    _MAX_VERBATIM_TURNS,
    _SESSION_TTL_SECONDS,
    load_session_memory,
    save_session_turn,
)


def test_session_memory_expires_after_ttl() -> None:
    key = "test-ttl-user:conv-1"
    save_session_turn(key, "hello", "hi there", now_ts=1000.0)
    assert len(load_session_memory(key, now_ts=1010.0).turns) == 1

    expired = load_session_memory(key, now_ts=1000.0 + _SESSION_TTL_SECONDS + 5)
    assert expired.turns == []
    assert expired.summary == ""


def test_session_memory_summarizes_when_exceeding_turn_or_token_budget() -> None:
    key = "test-budget-user:conv-2"
    base_ts = 2000.0
    for i in range(18):
        save_session_turn(
            key,
            f"Turn {i} looking for spicy veg dinner in Prayagraj " + ("x" * 100),
            f"Reply {i} found top rated kitchens " + ("y" * 120),
            now_ts=base_ts + i,
        )
    mem = load_session_memory(key, now_ts=base_ts + 25)
    assert len(mem.turns) <= _MAX_VERBATIM_TURNS
    assert mem.summary != ""
    assert len(mem.summary) <= _MAX_SUMMARY_CHARS
