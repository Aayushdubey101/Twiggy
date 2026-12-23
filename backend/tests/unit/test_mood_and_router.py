"""Unit tests for Hinglish mood/slang mapping and fast intent routing."""

from twiggy.modules.genie.intent_router import classify_intent_tier
from twiggy.modules.search.mood_mapper import is_mood_or_slang_query, match_mood_dish_terms


def test_mood_mapper_matches_meetha_craving() -> None:
    terms = match_mood_dish_terms("aaj mood hai kuch meetha khane ka")
    assert "rasmalai" in terms
    assert "gulab jamun" in terms
    assert is_mood_or_slang_query("kuch meetha") is True


def test_mood_mapper_matches_chatpata_and_heavy_hunger() -> None:
    spicy = match_mood_dish_terms("kuch chatpata teekha lao")
    assert "pani puri" in spicy or "chole bhature" in spicy

    heavy = match_mood_dish_terms("bhookh lagi hai tagdi pet bharne wala")
    assert "thali" in heavy
    assert "biryani" in heavy


def test_mood_mapper_returns_empty_for_exact_unknown_dish() -> None:
    assert match_mood_dish_terms("Imaginary Unicorn Biryani") == []
    assert is_mood_or_slang_query("Imaginary Unicorn Biryani") is False


def test_intent_router_classifies_fast_vs_standard() -> None:
    assert classify_intent_tier("Hi") == "fast"
    assert classify_intent_tier("Namaste!") == "fast"
    assert classify_intent_tier("Where is my order?") == "fast"
    assert classify_intent_tier("Show my cart") == "fast"
    assert classify_intent_tier("aaj mood hai kuch meetha khane ka") == "standard"
    assert classify_intent_tier("add 2 paneer paratha and preview my order") == "standard"
