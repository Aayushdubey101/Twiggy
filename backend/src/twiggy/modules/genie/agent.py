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
from twiggy.modules.genie.audit_log_service import emit_trace_span, record_tool_audit_log
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.modules.genie.instructions import GENIE_SYSTEM_INSTRUCTIONS
from twiggy.modules.genie.intent_router import classify_intent_tier
from twiggy.modules.genie.memory_store import load_persisted_turns, save_persisted_turn
from twiggy.modules.genie.output_checker import (
    extract_leaked_tool_call,
    strip_raw_tool_markup,
    verify_reply_order_status,
    verify_reply_prices,
    verify_reply_ratings,
)
from twiggy.config import get_settings
from twiggy.modules.genie.provider import (
    build_model_for_candidate,
    is_llm_configured,
    record_candidate_failure,
    record_candidate_success,
    select_router_candidates,
)
from twiggy.modules.orders.service import OrderService
from twiggy.modules.search.mood_mapper import match_mood_dish_terms
from twiggy.modules.support.service import SupportService
from twiggy.schemas.cart import AddToCartRequest
from twiggy.schemas.genie import GenieChatResponse
from twiggy.schemas.order import PlaceOrderRequest
from twiggy.schemas.restaurant import RestaurantSearchQuery
from twiggy.schemas.support import CreateSupportTicketRequest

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
    diet: str | None = None,
    max_price_for_two_paise: int | None = None,
    min_rating: float | None = None,
    max_distance_km: float | None = None,
    sort_by: str = "rating",
    open_only: bool = True,
    limit: int = 8,
) -> dict[str, Any]:
    """Search restaurants using fast deterministic SQL filtering.

    The authenticated user's city and dietary preference (veg/jain/eggetarian/nonveg)
    are applied automatically when `city` or `diet` is omitted. When the user
    explicitly requests a different diet (e.g. 'nonveg' for a friend), pass
    `diet='nonveg'` (or 'veg', 'jain', 'eggetarian'). NEVER ask the user for their city.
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

    valid_diets = {"veg", "jain", "eggetarian", "nonveg"}
    requested_diet = (diet or "").strip().lower().replace("-", "")
    if requested_diet == "vegetarian":
        requested_diet = "veg"
    elif requested_diet == "egg":
        requested_diet = "eggetarian"
    effective_diet = requested_diet if requested_diet in valid_diets else ctx.deps.user.diet

    valid_sort = (
        sort_by if sort_by in {"rating", "distance", "price_asc", "popular"} else "rating"
    )
    params = RestaurantSearchQuery(
        query=query,
        city=city or ctx.deps.user.city,
        cuisine=cleaned_cuisine,
        diet=effective_diet,
        max_price_for_two_paise=max_price_for_two_paise,
        min_rating=min_rating,
        lat=ctx.deps.user.latitude,
        lng=ctx.deps.user.longitude,
        max_distance_km=max_distance_km,
        sort_by=valid_sort,
        open_only=open_only,
        limit=max(1, min(limit, 25)),
    )
    async with ctx.deps.session_lock:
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
    diet: str | None = None,
    max_price_paise: int | None = None,
    open_only: bool = True,
    limit: int = 10,
) -> dict[str, Any]:
    """Fast deterministic dish search by name (e.g. 'rasgulla', 'chole bhature', 'dosa').

    Applies the user's dietary preference automatically when `diet` is omitted.
    When the user explicitly asks for another diet (e.g. 'nonveg' for a friend),
    pass `diet='nonveg'` (or 'veg', 'jain', 'eggetarian').
    """
    target_city = city or ctx.deps.user.city
    valid_diets = {"veg", "jain", "eggetarian", "nonveg"}
    requested_diet = (diet or "").strip().lower().replace("-", "")
    if requested_diet == "vegetarian":
        requested_diet = "veg"
    elif requested_diet == "egg":
        requested_diet = "eggetarian"
    effective_diet = requested_diet if requested_diet in valid_diets else ctx.deps.user.diet
    safe_limit = max(1, min(limit, 20))
    service = RestaurantService(ctx.deps.session)
    async with ctx.deps.session_lock:
        hits = await service.search_dishes(
            query=query,
            city=target_city,
            diet=effective_diet,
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
    if not hits:
        mood_terms = match_mood_dish_terms(query)
        if mood_terms:
            per_mood: list[list[Any]] = []
            for term in mood_terms[:4]:
                m_hits = await service.search_dishes(
                    query=term,
                    city=target_city,
                    diet=ctx.deps.user.diet,
                    open_only=open_only,
                    limit=40 if max_price_paise is not None else safe_limit,
                )
                if max_price_paise is not None:
                    m_hits = [h for h in m_hits if h.price_paise <= max_price_paise]
                if m_hits:
                    per_mood.append(m_hits)
            seen_ids_m: set[str] = set()
            merged_m: list[Any] = []
            idx_m = 0
            while len(merged_m) < safe_limit and any(idx_m < len(lst) for lst in per_mood):
                for lst in per_mood:
                    if idx_m < len(lst):
                        hit = lst[idx_m]
                        key = str(hit.menu_item_id)
                        if key not in seen_ids_m:
                            seen_ids_m.add(key)
                            merged_m.append(hit)
                            if len(merged_m) >= safe_limit:
                                break
                idx_m += 1
            hits = merged_m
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
    # Prioritize dishes whose name directly matches the requested keyword(s)
    # so UI dish cards stay strictly relevant (e.g. 'paneer' before unrelated dishes).
    kw_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]+", query.lower())
        if len(tok) >= 3 and tok not in {"veg", "non", "nonveg", "jain", "spicy", "mild", "under", "with", "and", "for", "the", "food", "dish", "dishes"}
    ]
    if kw_tokens and hits:
        hits = sorted(
            hits,
            key=lambda h: (
                0 if any(tok in (getattr(h, "dish_name", "") or getattr(h, "name", "")).lower() for tok in kw_tokens) else 1
            ),
        )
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
async def compare_restaurants(
    ctx: RunContext[GenieDeps],
    restaurant_ids: list[str] | None = None,
    query: str = "",
    city: str | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """Compare 2 to 4 restaurants or cafes side-by-side using real PostgreSQL data.

    Use whenever a user asks 'which is best among these', 'compare these 3 cafes',
    or wants rating, price for two, ETA, diet suitability, and popularity compared.
    """
    service = RestaurantService(ctx.deps.session)
    target_city = city or ctx.deps.user.city
    safe_limit = max(2, min(limit, 4))

    rows: list[Any] = []
    async with ctx.deps.session_lock:
        if restaurant_ids:
            for rid in restaurant_ids[:4]:
                try:
                    detail = await service.get_restaurant(UUID(rid))
                    rows.append(detail)
                except Exception:
                    continue
        if not rows:
            params = RestaurantSearchQuery(
                query=query,
                city=target_city,
                diet=ctx.deps.user.diet,
                lat=ctx.deps.user.latitude,
                lng=ctx.deps.user.longitude,
                sort_by="rating",
                open_only=True,
                limit=safe_limit,
            )
            rows, _ = await service.search(params)

    comparison = [
        {
            "id": str(r.id),
            "name": r.name,
            "rating": r.rating,
            "price_for_two_paise": r.price_for_two_paise,
            "estimated_delivery_minutes": r.estimated_delivery_minutes or r.avg_prep_time_minutes,
            "is_veg_only": r.is_veg_only,
            "is_jain_friendly": r.is_jain_friendly,
            "is_open": r.is_open,
            "area": r.area or r.city,
            "cuisines": list(r.cuisines or []),
            "view_count": getattr(r, "view_count", 0),
            "review_count": getattr(r, "review_count", 0),
            "is_famous": getattr(r, "is_famous", False),
        }
        for r in rows
    ]
    ctx.deps.record_tool(
        "compare_restaurants",
        arguments={"restaurant_ids": restaurant_ids or [], "query": query, "city": target_city},
        summary=f"Compared {len(comparison)} restaurant(s)",
    )
    payload = {"compared_count": len(comparison), "comparison": comparison}
    ctx.deps.record_output(payload)
    for r in rows[:3]:
        ctx.deps.add_card("restaurant", r.model_dump(mode="json"))
    return payload


@genie_agent.tool
async def get_menu(
    ctx: RunContext[GenieDeps],
    restaurant_id: str,
    max_price_paise: int | None = None,
) -> dict[str, Any]:
    """Fetch a restaurant menu filtered by diet and allergen safety rules."""
    try:
        async with ctx.deps.session_lock:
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
    override_diet: bool = False,
) -> dict[str, Any]:
    """Add a dish to the user's cart after backend guardrail checks.

    Keep `override_diet=False` by default. Set `override_diet=True` ONLY after
    explicitly warning the user about the diet mismatch and receiving their confirmation
    (e.g. ordering non-veg for a friend on a veg profile).
    """
    try:
        async with ctx.deps.session_lock:
            cart = await CartService(ctx.deps.session).add_item(
                ctx.deps.user,
                AddToCartRequest(
                    menu_item_id=UUID(menu_item_id),
                    quantity=quantity,
                    spice_preference=spice_preference,
                    special_instructions=special_instructions,
                    override_diet=override_diet,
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
    async with ctx.deps.session_lock:
        cart = await CartService(ctx.deps.session).view_cart(ctx.deps.user)
    ctx.deps.record_tool("view_cart", summary=f"{cart.item_count} item(s) in cart")
    data = cart.model_dump(mode="json")
    ctx.deps.record_output(data)
    return data


@genie_agent.tool
async def preview_order(
    ctx: RunContext[GenieDeps],
    default_payment_mode: str = "cod",
) -> dict[str, Any]:
    """Generate order totals and a single-use confirmation ID before ordering.

    Set `default_payment_mode='online'` whenever the user mentions UPI, QR, or online
    payment so the chat renders the inline UPI QR code automatically.
    """
    try:
        async with ctx.deps.session_lock:
            preview = await OrderService(ctx.deps.session).preview_order(ctx.deps.user)
        ctx.deps.record_tool(
            "preview_order",
            summary=f"Issued confirmation ID for ₹{preview.total_paise / 100:.2f}",
        )
        data = preview.model_dump(mode="json")
        mode = "online" if str(default_payment_mode).strip().lower() in {"online", "upi", "qr"} else "cod"
        data["default_payment_mode"] = mode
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
    delivery_city: str | None = None,
    high_value_approved: bool = False,
) -> dict[str, Any]:
    """Place an order using an explicitly approved confirmation ID.

    Always pass `delivery_city` matching the previewed restaurant's city when
    placing a cross-city order (e.g. ordering in Jaipur from a Prayagraj profile).
    """
    msg_l = (ctx.deps.current_user_message or "").lower()
    mentions_online_pay = bool(
        re.search(
            r"\b(upi|qr|online\s+pay\w*|already\s+paid|paid\s+already|payment\s+done|pay\s+online|gpay|phonepe|paytm)\b",
            msg_l,
        )
    )
    mentions_cod = bool(re.search(r"\b(cod|cash\s+on\s+delivery)\b", msg_l))
    if mentions_online_pay and not mentions_cod:
        ctx.deps.record_tool(
            "place_order",
            status="blocked",
            summary="Blocked: UPI/online payment requires QR confirmation button click",
        )
        return {
            "payment_required": True,
            "error": (
                "Online/UPI orders cannot be placed directly from chat text—even if payment is "
                "claimed as already completed. Call preview_order(default_payment_mode='online') "
                "so the user can scan the inline QR code and tap Pay Now."
            ),
        }
    try:
        effective_city = (delivery_city or "").strip() or None
        async with ctx.deps.session_lock:
            if not effective_city:
                cart_view = await CartService(ctx.deps.session).view_cart(ctx.deps.user)
                if cart_view.groups and len(cart_view.groups) == 1:
                    effective_city = cart_view.groups[0].restaurant_city
            order = await OrderService(ctx.deps.session).place_order(
                ctx.deps.user,
                PlaceOrderRequest(
                    confirmation_id=confirmation_id,
                    delivery_address=delivery_address,
                    delivery_city=effective_city,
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
        async with ctx.deps.session_lock:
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
    confirmed: bool = False,
) -> dict[str, Any]:
    """Cancel an eligible order ONLY after explicit user confirmation (`confirmed=True`)."""
    if not confirmed:
        ctx.deps.record_tool(
            "cancel_order",
            status="blocked",
            summary="Blocked: explicit user confirmation required before cancelling",
        )
        return {
            "confirmation_required": True,
            "error": (
                "Explicit user confirmation is required before cancelling an order. "
                "Please ask the user to confirm first."
            ),
        }
    try:
        async with ctx.deps.session_lock:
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


@genie_agent.tool
async def create_support_ticket(
    ctx: RunContext[GenieDeps],
    order_id: str,
    category: str = "other",
    description: str = "",
) -> dict[str, Any]:
    """Register a customer support complaint tied to a confirmed order ID."""
    valid_cats = {
        "late_delivery",
        "missing_item",
        "wrong_item",
        "quality",
        "payment_refund",
        "other",
    }
    safe_cat = category.strip().lower()
    if safe_cat not in valid_cats:
        safe_cat = "other"
    try:
        async with ctx.deps.session_lock:
            ticket = await SupportService(ctx.deps.session).create_ticket(
                ctx.deps.user,
                CreateSupportTicketRequest(
                    order_id=UUID(order_id),
                    category=safe_cat,  # type: ignore[arg-type]
                    description=description.strip() or "Customer reported an issue with this order.",
                ),
            )
        ctx.deps.record_tool(
            "create_support_ticket",
            arguments={"order_id": order_id, "category": safe_cat},
            summary=f"Registered ticket {ticket.ticket_code}",
        )
        data = ticket.model_dump(mode="json")
        ctx.deps.record_output(data)
        return data
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("create_support_ticket", status="error", summary=str(exc))
        return {"error": str(exc)}


@genie_agent.tool
async def get_support_tickets(ctx: RunContext[GenieDeps]) -> dict[str, Any]:
    """List customer support tickets submitted by the authenticated user."""
    async with ctx.deps.session_lock:
        tickets = await SupportService(ctx.deps.session).list_tickets(ctx.deps.user)
    ctx.deps.record_tool("get_support_tickets", summary=f"Found {len(tickets)} ticket(s)")
    data = {"total": len(tickets), "tickets": [t.model_dump(mode="json") for t in tickets]}
    ctx.deps.record_output(data)
    return data


@genie_agent.tool
async def check_refund_status(ctx: RunContext[GenieDeps], order_id: str) -> dict[str, Any]:
    """Check the refund lifecycle timeline for a cancelled order."""
    try:
        async with ctx.deps.session_lock:
            status = await SupportService(ctx.deps.session).get_refund_status(
                ctx.deps.user, UUID(order_id)
            )
        ctx.deps.record_tool("check_refund_status", summary=f"Refund stage: {status.current_stage}")
        data = status.model_dump(mode="json")
        ctx.deps.record_output(data)
        return data
    except (AppError, ValueError) as exc:
        ctx.deps.record_tool("check_refund_status", status="error", summary=str(exc))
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
    if not mem.turns:
        db_turns = await load_persisted_turns(
            deps.session,
            user_id=user.id,
            conversation_id=conv_id,
            limit=_MAX_VERBATIM_TURNS * 2,
        )
        for u_msg, a_msg in db_turns:
            save_session_turn(history_key, u_msg, a_msg)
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

    fav_dishes = ", ".join((user.favourite_dishes or [])[:6]) or "none yet"
    usual_rests = ", ".join((user.usual_restaurants or [])[:5]) or "none yet"
    contextual_prompt = (
        f"[Authenticated User Profile]\n"
        f"- Name: {user.full_name}\n"
        f"- City: {user.city}\n"
        f"- Address: {user.address or user.city}\n"
        f"- Diet: {user.diet}\n"
        f"- Allergens to avoid: {allergens_str}\n"
        f"- Budget: ₹{user.budget_paise / 100:.0f}\n"
        f"- Favourite dishes: {fav_dishes}\n"
        f"- Usual restaurants: {usual_rests}\n"
        f"IMPORTANT: You already know the user's name, city, address, diet, and allergens. "
        f"NEVER ask the user for their location, city, or dietary preference. "
        f"When they ask for restaurants 'near me' or 'best restaurant', immediately call "
        f"search_restaurants(city='{user.city}', sort_by='rating'). "
        f"When they ask for a specific dish, immediately call search_dishes(city='{user.city}')."
        f"{recent_order_block}"
        f"{history_block}\n\n"
        f"Current user message: {message}"
    )

    intent_tier = classify_intent_tier(message)
    deps.current_user_message = message
    cfg = get_settings()
    fast_override = cfg.llm_fast_model.strip() if intent_tier == "fast" and cfg.llm_fast_model.strip() else None
    candidates = select_router_candidates(cfg, fast_model_override=fast_override)
    turn_start = time.perf_counter()
    result = None
    last_exc: Exception | None = None
    used_candidate_key = ""
    attempts = 0
    for candidate in candidates:
        attempts += 1
        active_model = build_model_for_candidate(candidate, cfg)
        try:
            result = await genie_agent.run(contextual_prompt, deps=deps, model=active_model)
            record_candidate_success(candidate.key)
            used_candidate_key = candidate.key
            break
        except Exception as exc:
            record_candidate_failure(candidate.key, exc, settings=cfg)
            last_exc = exc
            emit_trace_span(
                "genie.router_fallback",
                latency_ms=int((time.perf_counter() - turn_start) * 1000),
                status="error",
                attributes={
                    "candidate": candidate.key,
                    "attempt": attempts,
                    "error_type": type(exc).__name__,
                },
            )
    if result is None:
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("No configured LLM candidates available in Smart LLM Router.")
    turn_latency_ms = int((time.perf_counter() - turn_start) * 1000)
    emit_trace_span(
        "genie.turn",
        latency_ms=turn_latency_ms,
        status="ok",
        attributes={
            "user_id": str(user.id),
            "conversation_id": conv_id,
            "intent_tier": intent_tier,
            "model_used": used_candidate_key,
            "attempts": attempts,
            "fallback_used": attempts > 1,
            "tool_count": len(deps.tool_trace),
        },
    )

    # Recover if a small local model emitted a raw JSON tool call instead of invoking it.
    leaked_call = extract_leaked_tool_call(result.output) if not deps.tool_trace else None
    if leaked_call and leaked_call[0] == "search_dishes":
        l_args = leaked_call[1]
        l_query = str(l_args.get("query") or message)
        l_city = str(l_args.get("city") or user.city)
        l_max = l_args.get("max_price_paise")
        l_max_int = int(l_max) if isinstance(l_max, (int, float)) else None
        service = RestaurantService(deps.session)
        hits = await service.search_dishes(
            query=l_query,
            city=l_city,
            diet=user.diet,
            open_only=True,
            limit=10,
        )
        if not hits:
            for term in match_mood_dish_terms(l_query)[:3] or ["thali", "paneer"]:
                hits = await service.search_dishes(
                    query=term,
                    city=l_city,
                    diet=user.diet,
                    open_only=True,
                    limit=10,
                )
                if hits:
                    break
        if l_max_int is not None:
            hits = [h for h in hits if h.price_paise <= l_max_int]
        deps.record_tool(
            "search_dishes",
            arguments={"query": l_query, "city": l_city, "max_price_paise": l_max_int},
            summary=f"Recovered {len(hits)} dish(es) from leaked tool JSON",
        )
        payload = {"total": len(hits), "dishes": [h.model_dump(mode="json") for h in hits]}
        deps.record_output(payload)
        for h in hits[:4]:
            deps.add_card("dish", h.model_dump(mode="json"))

    cleaned_output = strip_raw_tool_markup(result.output, has_cards=bool(deps.cards))
    msg_amounts = " ".join(
        f"₹{m}" for m in re.findall(r"(?<!\d)(\d{2,5})(?!\d)", message)
    )
    extra_allowed_text = (
        f"{message}\n{msg_amounts}\n₹{user.budget_paise / 100:.0f}\n{recent_order_block}"
    )
    check = verify_reply_prices(
        cleaned_output,
        deps.tool_outputs,
        extra_allowed_text=extra_allowed_text,
        has_cards=bool(deps.cards),
    )
    safe_reply = verify_reply_order_status(check.safe_reply, deps.tool_outputs)
    safe_reply, unverified_ratings = verify_reply_ratings(
        safe_reply,
        deps.tool_outputs,
        extra_allowed_text=message,
    )
    is_grounded = check.is_grounded and not unverified_ratings

    # Deterministic safety net: if the user explicitly asks to preview their order
    # and a small local model skipped calling preview_order, run it directly.
    msg_l = message.lower()
    called_names = {t.tool_name for t in deps.tool_trace}
    if (
        "preview_order" not in called_names
        and (
            ("preview" in msg_l and "order" in msg_l)
            or msg_l.strip() in {"preview", "checkout", "place my order", "place order"}
        )
    ):
        try:
            async with deps.session_lock:
                preview = await OrderService(deps.session).preview_order(deps.user)
            deps.record_tool(
                "preview_order",
                summary=f"Issued confirmation ID for ₹{preview.total_paise / 100:.2f}",
            )
            p_data = preview.model_dump(mode="json")
            deps.record_output(p_data)
            deps.add_card("order_preview", p_data)
            safe_reply = (
                f"Here is your order preview from **{preview.restaurant_name}**. "
                f"Total: **₹{preview.total_paise / 100:.2f}** (incl. delivery & GST). "
                f"Tap **Confirm & Place Order** below to place it."
            )
            is_grounded = True
        except AppError:
            pass

    # Deterministic safety net 2: if a small local model skipped calling search_dishes
    # when the user explicitly asked for food in a specific city, run search_dishes directly.
    if not deps.tool_trace and not any(
        w in msg_l for w in ("cancel", "ignore", "system prompt", "password", "drop table", "admin")
    ):
        known_cities = (
            "Prayagraj",
            "Lucknow",
            "Kanpur",
            "Varanasi",
            "Noida",
            "Delhi",
            "Jaipur",
            "Mumbai",
            "Bengaluru",
            "Hyderabad",
            "Pune",
            "Chandigarh",
            "Indore",
            "Bhopal",
            "Patna",
        )
        mentioned_city = next(
            (c for c in known_cities if re.search(rf"\b{re.escape(c)}\b", message, re.IGNORECASE)),
            None,
        )
        search_verbs = ("show", "search", "find", "dikhao", "batao", "suggest", "want", "get", "order")
        if mentioned_city and any(v in msg_l for v in search_verbs):
            dish_q = re.sub(
                r"\b(show|me|search|for|find|dikhao|batao|suggest|want|get|order|in|from|near|to|my|friend|dish|dishes|option|options|item|items|food|meal|meals|place|places)\b",
                " ",
                message,
                flags=re.IGNORECASE,
            )
            dish_q = re.sub(rf"\b{re.escape(mentioned_city)}\b", " ", dish_q, flags=re.IGNORECASE)
            dish_q = re.sub(r"\s+", " ", dish_q).strip(" ,?.!")
            if dish_q:
                service = RestaurantService(deps.session)
                terms = (
                    [t.strip() for t in re.split(r"\s+or\s+|[/,]", dish_q, flags=re.IGNORECASE) if t.strip()]
                    if re.search(r"\s+or\s+|[/,]", dish_q, flags=re.IGNORECASE)
                    else [dish_q]
                )
                merged_hits: list[Any] = []
                seen_ids: set[str] = set()
                async with deps.session_lock:
                    for term in terms[:3]:
                        t_hits = await service.search_dishes(
                            query=term,
                            city=mentioned_city,
                            diet=user.diet,
                            open_only=True,
                            limit=6,
                        )
                        for h in t_hits:
                            k = str(h.menu_item_id)
                            if k not in seen_ids:
                                seen_ids.add(k)
                                merged_hits.append(h)
                if merged_hits:
                    deps.record_tool(
                        "search_dishes",
                        arguments={"query": dish_q, "city": mentioned_city},
                        summary=f"Found {len(merged_hits)} matching dish(es) in {mentioned_city}",
                    )
                    d_payload = {
                        "total": len(merged_hits),
                        "dishes": [h.model_dump(mode="json") for h in merged_hits[:8]],
                    }
                    deps.record_output(d_payload)
                    for h in merged_hits[:4]:
                        deps.add_card("dish", h.model_dump(mode="json"))
                    top_lines = [
                        f"{i+1}. **{h.dish_name}** from **{h.restaurant_name}** · ₹{h.price_paise / 100:.2f}"
                        for i, h in enumerate(merged_hits[:4])
                    ]
                    safe_reply = (
                        f"Here are matching options in **{mentioned_city}**:\n"
                        + "\n".join(top_lines)
                    )
                    is_grounded = True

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
    await save_persisted_turn(
        deps.session,
        user_id=user.id,
        conversation_id=conv_id,
        user_message=message,
        assistant_reply=safe_reply,
    )

    cart = await CartService(deps.session).view_cart(deps.user)
    # If an order was already placed in this turn, drop any stale order_preview card
    # so the user never sees "Confirm & Place Order" for an already-placed order.
    placed_in_turn = any(
        t.tool_name == "place_order" and t.status in {"ok", "success"}
        for t in deps.tool_trace
    )
    final_cards = (
        [c for c in deps.cards if c.card_type != "order_preview"]
        if placed_in_turn
        else deps.cards
    )
    return GenieChatResponse(
        reply=safe_reply,
        conversation_id=conv_id,
        tool_trace=deps.tool_trace,
        cards=final_cards,
        grounded=is_grounded,
        cart_item_count=cart.item_count,
        cart_subtotal_paise=cart.subtotal_paise,
    )
