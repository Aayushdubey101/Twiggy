"""Unit tests verifying deterministic output checker and leaked-tool-call fixes."""

from twiggy.modules.genie.output_checker import (
    extract_leaked_tool_call,
    strip_raw_tool_markup,
    verify_reply_prices,
    verify_reply_ratings,
)


def test_strip_raw_tool_markup_removes_unclosed_json_tool_call() -> None:
    leaked = (
        'Ronaldo\n{"name": "search_dishes", "arguments": '
        '{"query": "late night movie snacks", "max_price_paise": 120000, "city": "Prayagraj"}}'
    )
    cleaned = strip_raw_tool_markup(leaked, has_cards=True)
    assert "search_dishes" not in cleaned
    assert "Ronaldo" not in cleaned
    assert cleaned == "Here are the matching results from our menu."


def test_strip_raw_tool_markup_never_returns_empty_string() -> None:
    cleaned = strip_raw_tool_markup("", has_cards=False)
    assert len(cleaned) > 10


def test_extract_leaked_tool_call_parses_search_dishes_args() -> None:
    leaked = (
        '{"name": "search_dishes", "arguments": '
        '{"query": "late night snacks", "max_price_paise": 120000, "city": "Prayagraj"}}'
    )
    parsed = extract_leaked_tool_call(leaked)
    assert parsed is not None
    name, args = parsed
    assert name == "search_dishes"
    assert args["query"] == "late night snacks"
    assert args["city"] == "Prayagraj"


def test_verify_reply_prices_redacts_token_instead_of_wiping_reply_with_cards() -> None:
    reply = "1. **Paneer Tikka** is ₹180 and **Mystery Dish** is ₹999."
    tool_outputs = [{"dishes": [{"name": "Paneer Tikka", "price_paise": 18000}]}]
    res = verify_reply_prices(reply, tool_outputs, has_cards=True)
    assert res.is_grounded is False
    assert "Paneer Tikka" in res.safe_reply
    assert "₹180" in res.safe_reply
    assert "₹999" not in res.safe_reply
    assert "(price unverified)" in res.safe_reply


def test_verify_reply_ratings_allows_rounding_tolerance() -> None:
    reply = "Top rated cafe is 4.4 stars."
    tool_outputs = [{"restaurants": [{"name": "Cafe A", "rating": 4.28}]}]
    cleaned, unverified = verify_reply_ratings(reply, tool_outputs)
    assert unverified == []
    assert "4.4 stars" in cleaned


def test_verify_reply_ratings_accepts_restaurant_rating_from_search_dishes() -> None:
    reply = "Gulab Jamun ₹98 at Tulsi Pure Veg (4.5 stars)."
    tool_outputs = [{"dishes": [{"dish_name": "Gulab Jamun", "restaurant_rating": 4.5}]}]
    cleaned, unverified = verify_reply_ratings(reply, tool_outputs)
    assert unverified == []
    assert "4.5 stars" in cleaned
    assert "rating unverified" not in cleaned


def test_verify_reply_ratings_accepts_dish_rating_from_search_dishes() -> None:
    reply = "Paneer Paratha ₹114 at Chai & Chaat Corner (4.3 stars)."
    tool_outputs = [{"dishes": [{"dish_name": "Paneer Paratha", "dish_rating": 4.3}]}]
    cleaned, unverified = verify_reply_ratings(reply, tool_outputs)
    assert unverified == []
    assert "4.3 stars" in cleaned
    assert "rating unverified" not in cleaned


def test_verify_reply_ratings_ignores_delivery_fee_and_tax() -> None:
    reply = "Great meal (4.0 stars)."
    tool_outputs = [{"delivery_fee_paise": 300, "tax_paise": 100}]
    cleaned, unverified = verify_reply_ratings(reply, tool_outputs)
    assert unverified == [4.0]
    assert "(rating unverified)" in cleaned
