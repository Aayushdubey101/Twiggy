"""Twiggy Genie Pydantic AI agent reusing the shared commerce service layer."""

import re
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from pydantic_ai import Agent, RunContext

from twiggy.core.exceptions import AppError
from twiggy.modules.cart.service import CartService
from twiggy.modules.catalog.menu_service import MenuService
from twiggy.modules.catalog.restaurant_service import RestaurantService
from twiggy.modules.genie.audit_log_service import record_tool_audit_log
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.modules.genie.instructions import GENIE_SYSTEM_INSTRUCTIONS
from twiggy.modules.genie.output_checker import (
    strip_raw_tool_markup,
    verify_reply_order_status,
    verify_reply_prices,
)
from twiggy.modules.genie.provider import build_fallback_model, build_model, is_llm_configured
from twiggy.modules.orders.service import OrderService
from twiggy.schemas.cart import AddToCartRequest
from twiggy.schemas.genie import GenieChatResponse
from twiggy.schemas.order import PlaceOrderRequest
from twiggy.schemas.restaurant import RestaurantSearchQuery

# Model is resolved dynamically per run so switching LLM_PROVIDER in .env requires no code edits.
genie_agent: Agent[GenieDeps, str] = Agent(
    deps_type=GenieDeps,
    instructions=GENIE_SYSTEM_INSTRUCTIONS,
    defer_model_check=True,
    retries=1,
)


# Bounded, TTL-expiring per-session conversation memory so stale chats never bleed
# into new visits and prompts stay compact without extra LLM summarization calls.
_SESSION_TTL_SECONDS = 30 * 60  # 30 minutes inactivity expires context
_MAX_VERBATIM_TURNS = 12
_MAX_CONTEXT_CHARS = 40000  # ~10k tokens budget (4 chars/token heuristic)
_MAX_SUMMARY_CHARS = 2500


@dataclass
class _SessionMemory:
    summary: str = ""
    turns: list[tuple[str, str]] = field(default_factory=list)
    last_active_ts: float = field(default_factory=time.time)


_CONVERSATION_MEMORY: dict[str, _SessionMemory] = {}


def _estimate_chars(mem: _SessionMemory) -> int:
    total = len(mem.summary)
    for u_msg, a_msg in mem.turns:
        total += len(u_msg) + len(a_msg)
    return total


def _compact_session_memory(mem: _SessionMemory) -> None:
    """Fold older turns into a short plain summary whenever token/turn budget is exceeded."""
    while len(mem.turns) > _MAX_VERBATIM_TURNS or (
        len(mem.turns) > 1 and _estimate_chars(mem) > _MAX_CONTEXT_CHARS
    ):
        old_u, old_a = mem.turns.pop(0)
        snippet = f"User asked: {old_u[:80]}; replied: {old_a[:100]}."
        combined = f"{mem.summary} {snippet}".strip()
        if len(combined) > _MAX_SUMMARY_CHARS:
            combined = "..." + combined[-(_MAX_SUMMARY_CHARS - 3) :]
        mem.summary = combined


def load_session_memory(history_key: str, *, now_ts: float | None = None) -> _SessionMemory:
    """Return active session memory, dropping stale sessions past TTL."""
    now = now_ts if now_ts is not None else time.time()
    mem = _CONVERSATION_MEMORY.get(history_key)
    if mem is None or (now - mem.last_active_ts) > _SESSION_TTL_SECONDS:
        fresh = _SessionMemory(last_active_ts=now)
        _CONVERSATION_MEMORY[history_key] = fresh
        return fresh
    return mem


def save_session_turn(
    history_key: str,
    user_message: str,
    assistant_reply: str,
    *,
    now_ts: float | None = None,
) -> _SessionMemory:
    """Append a turn, compact older history under budget, and refresh TTL."""
    now = now_ts if now_ts is not None else time.time()
    mem = load_session_memory(history_key, now_ts=now)
    mem.turns.append((user_message, assistant_reply))
    mem.last_active_ts = now
    _compact_session_memory(mem)
    return mem


@genie_agent.tool
async def search_restaurants(
    ctx: RunContext[GenieDeps],
    query: str = "",
    city: str | None = None,
    cuisine: str | None = None,
    max_price_for_two_paise: int | None = None,
    min_rating: float | None = None,
    max_distance_km: float | None = None,
    sort_by: str = "rating",
    open_only: bool = True,
    limit: int = 8,
) -> dict[str, Any]:
    """Search restaurants using fast deterministic SQL filtering.

    The authenticated user's city and dietary preference (veg/jain/eggetarian/nonveg)
    are applied automatically when `city` is omitted. NEVER ask the user for their city.
    Use `cuisine` only for culinary styles like 'North Indian', 'South Indian', 'Chinese',
    or 'Biryani'. Use `min_rating=4.0` for '4+ star', `sort_by='rating'` for best rated,
    `sort_by='distance'` for nearest/near-me, and `sort_by='popular'` for famous,
    most-viewed, or most-reviewed restaurants.
    """
    cleaned_cuisine = (cuisine or "").strip() or None
    if cleaned_cuisine and cleaned_cuisine.lower() in {
        "veg",
        "vegetarian",
        "nonveg",
        "non-veg",
        "jain",
        "egg",
        "eggetarian",
        "any",
        "all",
    }:
        cleaned_cuisine = None

    valid_sort = (
        sort_by if sort_by in {"rating", "distance", "price_asc", "popular"} else "rating"
    )
    params = RestaurantSearchQuery(
        query=query,
        city=city or ctx.deps.user.city,
        cuisine=cleaned_cuisine,
        diet=ctx.deps.user.diet,
        max_price_for_two_paise=max_price_for_two_paise,
        min_rating=min_rating,
        lat=ctx.deps.user.latitude,
        lng=ctx.deps.user.longitude,
        max_distance_km=max_distance_km,
        sort_by=valid_sort,
        open_only=open_only,
        limit=max(1, min(limit, 25)),
    )
    items, total = await RestaurantService(ctx.deps.session).search(params)
    ctx.deps.record_tool(
        "search_restaurants",
        arguments={
            "query": query,
            "city": params.city,
            "cuisine": cleaned_cuisine,
            "min_rating": min_rating,
            "sort_by": valid_sort,
        },
        summary=f"Found {total} matching restaurant(s)",
    )
    payload = {
        "total": total,
        "restaurants": [item.model_dump(mode="json") for item in items],
    }
    ctx.deps.record_output(payload)
    for item in items[:3]:
        ctx.deps.add_card("restaurant", item.model_dump(mode="json"))
    return payload


@genie_agent.tool
async def search_dishes(
    ctx: RunContext[GenieDeps],
    query: str,
    city: str | None = None,
    max_price_paise: int | None = None,
    open_only: bool = True,
    limit: int = 10,
) -> dict[str, Any]:
    """Fast deterministic dish search by name (e.g. 'rasgulla', 'chole bhature', 'dosa').

    Applies the user's dietary preference automatically and ranks by highest restaurant
    rating first, then lowest dish price. Prefer this tool whenever the user asks for a
    specific dish, snack, drink pairing, or budget meal (set `max_price_paise`, e.g.
    `20000` for under ₹200).
    """
    target_city = city or ctx.deps.user.city
    safe_limit = max(1, min(limit, 20))
    service = RestaurantService(ctx.deps.session)
    hits = await service.search_dishes(
        query=query,
        city=target_city,
        diet=ctx.deps.user.diet,
        open_only=open_only,
        limit=40 if max_price_paise is not None else safe_limit,
    )
    if not hits and re.search(r"\s+or\s+|[/,]", query, flags=re.IGNORECASE):
        terms = [
            t.strip()
            for t in re.split(r"\s+or\s+|[/,]", query, flags=re.IGNORECASE)
            if t.strip()
        ]
        per_term: list[list[Any]] = []
        for term in terms[:4]:
            term_hits = await service.search_dishes(
                query=term,
                city=target_city,
                diet=ctx.deps.user.diet,
                open_only=open_only,
                limit=40 if max_price_paise is not None else safe_limit,
            )
            if max_price_paise is not None:
                term_hits = [h for h in term_hits if h.price_paise <= max_price_paise]
            if term_hits:
                per_term.append(term_hits)
        seen_ids: set[str] = set()
        merged: list[Any] = []
        idx = 0
        while len(merged) < safe_limit and any(idx < len(lst) for lst in per_term):
            for lst in per_term:
                if idx < len(lst):
                    hit = lst[idx]
                    key = str(hit.menu_item_id)
                    if key not in seen_ids:
                        seen_ids.add(key)
                        merged.append(hit)
                        if len(merged) >= safe_limit:
                            break
            idx += 1
        hits = merged
    if not hits and query.strip().lower() in {
        "dinner",
        "lunch",
        "breakfast",
        "meal",
        "meals",
        "food",
        "suggestions",
        "suggest",
        "anything",
        "khana",
    }:
        for fallback_q in ("thali", "paneer", "biryani"):
            fallback_hits = await service.search_dishes(
                query=fallback_q,
                city=target_city,
                diet=ctx.deps.user.diet,
                open_only=open_only,
                limit=40 if max_price_paise is not None else safe_limit,
            )
            if fallback_hits:
                hits = fallback_hits
                break
    if max_price_paise is not None:
        hits = [h for h in hits if h.price_paise <= max_price_paise]
    hits = hits[:safe_limit]
    ctx.deps.record_tool(
        "search_dishes",
        arguments={
            "query": query,
            "city": target_city,
            "max_price_paise": max_price_paise,
        },
        summary=f"Found {len(hits)} matching dish(es)",
    )
    payload = {
        "total": len(hits),
        "dishes": [hit.model_dump(mode="json") for hit in hits],
    }
    ctx.deps.record_output(payload)
    for hit in hits[:4]:
        ctx.deps.add_card("dish", hit.model_dump(mode="json"))
    return payload


@genie_agent.tool
async def get_menu(
    ctx: RunContext[GenieDeps],
    restaurant_id: str,
    max_price_paise: int | None = None,
) -> dict[str, Any]:
    """Fetch a restaurant menu filtered by diet and allergen safety rules."""
    try:
        menu = await MenuService(ctx.deps.session).get_menu(
            UUID(restaurant_id),
            diet=ctx.deps.user.diet,
            excluded_allergens=list(ctx.deps.user.allergens or []),
            max_price_paise=max_price_paise,
        )
        ctx.deps.record_tool(
            "get_menu",
            arguments={"restaurant_id": restaurant_id},
            summary=f"Loaded {menu.total_items} safe menu item(s)",
        )
        data = menu.model_dump(mode="json")
        ctx.deps.record_output(data)
        return data
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("get_menu", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def add_to_cart(
    ctx: RunContext[GenieDeps],
    menu_item_id: str,
    quantity: int = 1,
    spice_preference: str | None = None,
    special_instructions: str | None = None,
) -> dict[str, Any]:
    """Add a dish to the user's cart after backend guardrail checks."""
    try:
        cart = await CartService(ctx.deps.session).add_item(
            ctx.deps.user,
            AddToCartRequest(
                menu_item_id=UUID(menu_item_id),
                quantity=quantity,
                spice_preference=spice_preference,
                special_instructions=special_instructions,
            ),
        )
        ctx.deps.record_tool(
            "add_to_cart",
            arguments={"menu_item_id": menu_item_id, "quantity": quantity},
            summary=f"Cart now has {cart.item_count} item(s)",
        )
        data = cart.model_dump(mode="json")
        ctx.deps.record_output(data)
        return data
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("add_to_cart", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def view_cart(ctx: RunContext[GenieDeps]) -> dict[str, Any]:
    """Inspect the user's active cart."""
    cart = await CartService(ctx.deps.session).view_cart(ctx.deps.user)
    ctx.deps.record_tool("view_cart", summary=f"{cart.item_count} item(s) in cart")
    data = cart.model_dump(mode="json")
    ctx.deps.record_output(data)
    return data


@genie_agent.tool
async def preview_order(ctx: RunContext[GenieDeps]) -> dict[str, Any]:
    """Generate order totals and a single-use confirmation ID before ordering."""
    try:
        preview = await OrderService(ctx.deps.session).preview_order(ctx.deps.user)
        ctx.deps.record_tool(
            "preview_order",
            summary=f"Issued confirmation ID for ₹{preview.total_paise / 100:.2f}",
        )
        data = preview.model_dump(mode="json")
        ctx.deps.record_output(data)
        ctx.deps.add_card("order_preview", data)
        return data
    except AppError as exc:
        ctx.deps.record_tool("preview_order", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def place_order(
    ctx: RunContext[GenieDeps],
    confirmation_id: str,
    delivery_address: str | None = None,
    high_value_approved: bool = False,
) -> dict[str, Any]:
    """Place an order using an explicitly approved confirmation ID."""
    try:
        order = await OrderService(ctx.deps.session).place_order(
            ctx.deps.user,
            PlaceOrderRequest(
                confirmation_id=confirmation_id,
                delivery_address=delivery_address,
                high_value_approved=high_value_approved,
            ),
        )
        ctx.deps.record_tool(
            "place_order",
            arguments={"confirmation_id": confirmation_id},
            summary=f"Order {order.id} placed",
        )
        data = order.model_dump(mode="json")
        ctx.deps.record_output(data)
        ctx.deps.add_card("order_status", data)
        return data
    except AppError as exc:
        ctx.deps.record_tool("place_order", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def track_order(ctx: RunContext[GenieDeps], order_id: str) -> dict[str, Any]:
    """Fetch order status and timeline for the authenticated user."""
    try:
        order = await OrderService(ctx.deps.session).get_order(ctx.deps.user, UUID(order_id))
        ctx.deps.record_tool("track_order", summary=f"Status: {order.status}")
        data = order.model_dump(mode="json")
        ctx.deps.record_output(data)
        ctx.deps.add_card("order_status", data)
        return data
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("track_order", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def cancel_order(
    ctx: RunContext[GenieDeps],
    order_id: str,
    reason: str | None = None,
) -> dict[str, Any]:
    """Cancel an eligible order owned by the authenticated user."""
    try:
        order = await OrderService(ctx.deps.session).cancel_order(
            ctx.deps.user,
            UUID(order_id),
            reason=reason,
        )
        ctx.deps.record_tool("cancel_order", summary=f"Order cancelled: {order.id}")
        return order.model_dump(mode="json")
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("cancel_order", status="error", summary=str(exc))
        return {"error": str(exc)}


async def run_genie_turn(
    *,
    deps: GenieDeps,
    message: str,
    conversation_id: str | None = None,
) -> GenieChatResponse:
    """Execute one Genie turn and return reply, tool trace, and cart snapshot."""
    conv_id = conversation_id or uuid4().hex

    if not is_llm_configured():
        cart = await CartService(deps.session).view_cart(deps.user)
        return GenieChatResponse(
            reply=(
                "LLM provider is not configured in backend/.env. "
                "For local dev use LLM_PROVIDER=ollama with OLLAMA_BASE_URL; "
                "for deployment set LLM_PROVIDER=gemini (GEMINI_API_KEY) "
                "or LLM_PROVIDER=groq (GROQ_API_KEY). "
                "You can still use the REST APIs and /mcp tools directly."
            ),
            conversation_id=conv_id,
            tool_trace=[],
            cart_item_count=cart.item_count,
            cart_subtotal_paise=cart.subtotal_paise,
        )

    user = deps.user
    allergens_str = ", ".join(user.allergens or []) or "none"
    history_key = f"{user.id}:{conv_id}"
    mem = load_session_memory(history_key)

    history_parts: list[str] = []
    if mem.summary:
        history_parts.append(f"Earlier summary: {mem.summary}")
    if mem.turns:
        for u_msg, a_msg in mem.turns:
            history_parts.append(f"User: {u_msg}\nAssistant: {a_msg}")
    history_block = (
        "\n\nRecent conversation:\n" + "\n".join(history_parts) if history_parts else ""
    )

    recent_order_block = ""
    try:
        recent_orders = await OrderService(deps.session).list_orders(user, limit=2)
        if recent_orders:
            lines = [
                f"- id={o.id} | status={o.status} | restaurant={o.restaurant_name} | "
                f"total=₹{o.total_paise / 100:.2f}"
                for o in recent_orders
            ]
            recent_order_block = "\n\n[Recent Order Context]\n" + "\n".join(lines)
    except Exception:
        recent_order_block = ""

    contextual_prompt = (
        f"[Authenticated User Profile]\n"
        f"- Name: {user.full_name}\n"
        f"- City: {user.city}\n"
        f"- Address: {user.address or user.city}\n"
        f"- Diet: {user.diet}\n"
        f"- Allergens to avoid: {allergens_str}\n"
        f"- Budget: ₹{user.budget_paise / 100:.0f}\n"
        f"IMPORTANT: You already know the user's name, city, address, diet, and allergens. "
        f"NEVER ask the user for their location, city, or dietary preference. "
        f"When they ask for restaurants 'near me' or 'best restaurant', immediately call "
        f"search_restaurants(city='{user.city}', sort_by='rating'). "
        f"When they ask for a specific dish, immediately call search_dishes(city='{user.city}')."
        f"{recent_order_block}"
        f"{history_block}\n\n"
        f"Current user message: {message}"
    )

    turn_start = time.perf_counter()
    try:
        result = await genie_agent.run(contextual_prompt, deps=deps, model=build_model())
    except Exception:
        fallback = build_fallback_model()
        if fallback is None:
            raise
        result = await genie_agent.run(contextual_prompt, deps=deps, model=fallback)
    turn_latency_ms = int((time.perf_counter() - turn_start) * 1000)

    cleaned_output = strip_raw_tool_markup(result.output, has_cards=bool(deps.cards))
    extra_allowed_text = f"{message}\n₹{user.budget_paise / 100:.0f}"
    check = verify_reply_prices(
        cleaned_output,
        deps.tool_outputs,
        extra_allowed_text=extra_allowed_text,
        has_cards=bool(deps.cards),
    )
    safe_reply = verify_reply_order_status(check.safe_reply, deps.tool_outputs)

    for trace in deps.tool_trace:
        await record_tool_audit_log(
            deps.session,
            user_id=user.id,
            channel="genie",
            tool_name=trace.tool_name,
            arguments=trace.arguments,
            status=trace.status,
            latency_ms=turn_latency_ms,
        )
    if deps.tool_trace:
        await deps.session.commit()

    save_session_turn(history_key, message, safe_reply)

    cart = await CartService(deps.session).view_cart(deps.user)
    return GenieChatResponse(
        reply=safe_reply,
        conversation_id=conv_id,
        tool_trace=deps.tool_trace,
        cards=deps.cards,
        grounded=check.is_grounded,
        cart_item_count=cart.item_count,
        cart_subtotal_paise=cart.subtotal_paise,
    )
