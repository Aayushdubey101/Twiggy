"""Unit tests for the deterministic Genie hallucination output checker."""

from twiggy.modules.genie.output_checker import verify_reply_prices


def test_grounded_reply_passes_price_verification() -> None:
    tool_outputs = [
        {
            "dishes": [
                {"name": "Rasgulla", "price_paise": 12000},
                {"name": "Kulhad Lassi", "price_paise": 9500},
            ]
        }
    ]
    res = verify_reply_prices(
        "Rasgulla is ₹120 and Kulhad Lassi is Rs. 95.",
        tool_outputs,
    )
    assert res.is_grounded is True
    assert res.unverified_prices_inr == []


def test_hallucinated_price_is_blocked() -> None:
    tool_outputs = [
        {
            "dishes": [
                {"name": "Rasgulla", "price_paise": 12000},
            ]
        }
    ]
    res = verify_reply_prices(
        "Rasgulla is only ₹49 today!",
        tool_outputs,
    )
    assert res.is_grounded is False
    assert res.unverified_prices_inr == [49]
    assert "49" not in res.safe_reply
    assert "(price unverified)" in res.safe_reply
    assert "Rasgulla" in res.safe_reply
