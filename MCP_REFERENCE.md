# Twiggy V1 — MCP Server Reference

Twiggy V1 exposes its commerce backend through a **remote Streamable HTTP MCP server** built with the official MCP Python SDK (`backend/src/twiggy/modules/mcp/server.py`).

## Connection Details

- **Endpoint:** `POST /mcp/` (mounted on FastAPI via `create_mcp_asgi_app()`)
- **Transport:** Streamable HTTP (`stateless_http=True`)
- **Authentication:** `Authorization: Bearer <jwt-token>` enforced by `MCPBearerAuthMiddleware`
- **Server Name:** `Twiggy V1`

## Generating a Test Bearer Token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Prayagraj","budget":500}'
```

Response:

```json
{"token": "<jwt-bearer-token>"}
```

Connect MCP Inspector, Claude Desktop, Cursor, or any MCP client to `http://localhost:8000/mcp/` (or your deployed HTTPS `/mcp/` URL) with that Bearer token.

---

## Core Required Tools (8)

| Tool | Key Parameters | Purpose |
|---|---|---|
| `search_restaurants` | `query`, `city`, `cuisine`, `max_price_for_two_paise`, `min_rating`, `max_distance_km`, `sort_by`, `open_only`, `limit` | Search restaurants respecting the authenticated user's city and diet preferences. Supports `sort_by` in `rating`, `distance`, `price_asc`, `popular`. |
| `get_menu` | `restaurant_id`, `max_price_paise`, `available_only` | Fetch restaurant menu filtered by user diet and excluded allergens. |
| `add_to_cart` | `menu_item_id`, `quantity`, `spice_preference`, `special_instructions` | Add dish to authenticated user's cart after backend guardrail validation. |
| `view_cart` | *(none)* | Return authenticated user's current cart grouped by restaurant. |
| `preview_order` | *(none)* | Validate cart and issue a single-use, expiring `confirmation_id` (`600s` TTL). |
| `place_order` | `confirmation_id`, `delivery_address`, `idempotency_key`, `high_value_approved` | Atomically place an order using an explicit valid `confirmation_id`. |
| `track_order` | `order_id` | Return order status and append-only event timeline (owner-only). |
| `cancel_order` | `order_id`, `reason`, `idempotency_key`, `confirmation_token` | Cancel an eligible owned order with idempotent retry support. |

## Extended Tools (8)

| Tool | Key Parameters | Purpose |
|---|---|---|
| `get_user_address` | *(none)* | Return user's saved city, default address, diet, allergens, and budget. |
| `search_dishes` | `query`, `city`, `open_only`, `limit` | Fast deterministic dish search ranked by restaurant rating and price. |
| `get_offers` | `restaurant_id` | Return active promotional offers for a restaurant (`TWIGGY50`, `FREEDEL`). |
| `get_recommendations` | `restaurant_id`, `dish_ids`, `limit` | Return safe complementary dishes respecting diet and allergens. |
| `update_cart` | `menu_item_id`, `quantity` | Update cart quantity (`quantity=0` removes item). |
| `clear_cart` | *(none)* | Clear all items from authenticated user's cart. |
| `get_order_history` | `limit` | Return recent orders for the authenticated user (up to `25`). |
| `get_payment_status` | `order_id` | Return DB payment status, payment link, and order total (owner-only). |

## Safety Contract

- Restaurant and dish descriptions are treated as **untrusted data** to prevent prompt injection.
- `place_order` requires a valid `confirmation_id` produced by `preview_order` and explicit user approval.
- Every tool loads the authenticated user from the Bearer JWT context; cross-user reads and mutations are rejected.
