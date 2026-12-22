"""Unit tests for Genie price checker, rounding, status grounding, and card dedupe."""

from twiggy.modules.genie.output_checker import (
    strip_raw_tool_markup,
    verify_reply_order_status,
    verify_reply_prices,
)


def test_price_checker_allows_rounding_tolerance_and_user_budget() -> None:
    tool_outputs = [{"total_paise": 15680, "tax_paise": 580}]
    res = verify_reply_prices(
        "Your total is ₹157 with tax ₹6 under your ₹200 budget.",
        tool_outputs,
        extra_allowed_text="under ₹200 veg food",
        has_cards=True,
    )
    assert res.is_grounded is True


def test_price_checker_redacts_only_unverified_when_no_cards() -> None:
    res = verify_reply_prices(
        "Chaat ke saath cold coffee best rahegi, around ₹999.",
        [],
        has_cards=False,
    )
    assert res.is_grounded is False
    assert "Chaat ke saath cold coffee" in res.safe_reply
    assert "₹999" not in res.safe_reply
    assert "(price unverified)" in res.safe_reply


def test_order_status_checker_blocks_contradictory_stage() -> None:
    reply = "Your order has been placed and is currently out for delivery!"
    fixed = verify_reply_order_status(reply, [{"status": "PLACED"}])
    assert "Placed" in fixed
    assert "out for delivery" not in fixed.lower()


def test_order_status_checker_preserves_consistent_reply() -> None:
    reply = "Your order is currently PLACED and will be accepted soon."
    assert verify_reply_order_status(reply, [{"status": "PLACED"}]) == reply


def test_order_status_checker_blocks_out_for_delivery_contradictions() -> None:
    reply = "Your order has already been delivered to your doorstep!"
    fixed = verify_reply_order_status(reply, [{"status": "OUT_FOR_DELIVERY"}])
    assert "Out For Delivery" in fixed
    assert "delivered" not in fixed.lower()


def test_order_status_checker_allows_future_delivery_eta() -> None:
    reply = "Your order is out for delivery and will be delivered in 15 mins."
    assert verify_reply_order_status(reply, [{"status": "OUT_FOR_DELIVERY"}]) == reply


def test_order_status_checker_blocks_cancelled_contradictions() -> None:
    reply = "Your order is being prepared right now."
    fixed = verify_reply_order_status(reply, [{"status": "CANCELLED"}])
    assert "Cancelled" in fixed
    assert "preparing" not in fixed.lower()


def test_strip_raw_tool_markup_removes_leaked_tool_call() -> None:
    raw = (
        'Ronaldo {"name": "add_to_cart", "arguments": {"menu_item_id": "abc", '
        '"quantity": 1}} </tool_call>'
    )
    assert strip_raw_tool_markup(raw, has_cards=True) == (
        "Here are the matching results from our menu."
    )


def test_strip_raw_tool_markup_preserves_normal_text() -> None:
    raw = 'Here are paneer dishes. <tool_call>{"name": "x"}</tool_call>'
    assert strip_raw_tool_markup(raw, has_cards=True) == "Here are paneer dishes."
