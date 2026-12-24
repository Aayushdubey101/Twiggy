# Twiggy V1 — API Reference

Base URL (local): `http://localhost:8000`
Versioned prefix: `/api/v1`

## Authentication

- Protected endpoints expect: `Authorization: Bearer <jwt-token>`
- Automated evaluation token creation: `POST /api/eval/token`
- Token expiry defaults: `60` min (`access_token_expire_minutes`), `120` min (`eval_token_expire_minutes`).

### Common Error Responses

| HTTP Status | Meaning |
|---|---|
| `401 Unauthorized` | Missing, expired, or invalid JWT token (user-friendly auth error message returned) |
| `403 Forbidden` | Authenticated user does not own the requested resource |
| `404 Not Found` | Restaurant, menu item, order, or ticket not found |
| `409 Conflict` | Business conflict (e.g., invalid confirmation state or stale cart version) |
| `422 Unprocessable Entity` | Pydantic request validation error with field-level `details.errors` |
| `429 Too Many Requests` | Redis rate limiter triggered (`120/min` default, `30/min` auth) |

---

## Root & Evaluation Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health/live` | Public | Backend liveness probe |
| `GET` | `/health/ready` | Public | Backend readiness probe (DB/infra) |
| `POST` | `/api/eval/token` | Public | Creates a fresh eval user from `{diet, allergens, city, budget}` and returns `{"token": "..."}` |
| `POST` | `/mcp/` | Bearer JWT | Remote Streamable HTTP MCP server (`MCP_REFERENCE.md`) |

---

## API v1 Routers (`backend/src/twiggy/api/v1/router.py`)

### Health & Auth
- `health_router`: `/api/v1/health/live`
- `auth_router`: User signup, login, and current session endpoints

### Profile
- `profile_router`: Read and update user `city`, `address`, `diet`, `allergens`, `budget_paise`, and coordinates

### Catalog & Recommendations
- `restaurants_router`: Restaurant search with `query`, `city`, `cuisine`, strict `diet` (`veg`, `jain`, `eggetarian`, `nonveg`), `min_rating`, `max_price_for_two_paise`, `sort_by`
- `menus_router`: Restaurant menu retrieval, dish search, and safe diet/allergen-filtered recommendations (`/menu/recommendations`)

### Cart & Orders
- `cart_router`: View grouped multi-restaurant cart, add item (with optional `override_diet`), update quantity, remove item, clear cart
- `orders_router`:
  - Preview order (computes per-kitchen totals & issues single-use `confirmation_id`)
  - Place order (creates independent orders per kitchen linked by `checkout_group_id` + `sibling_order_ids`)
  - List user orders, get order detail/tracking timeline, cancel eligible order
- `payments_router`: Payment record creation, status check, and online/UPI confirmation flow
- `group_orders_router`: Shared group ordering endpoints backing `/group/[code]`

### Genie AI, Suggestions & Voice
- `genie_router`: Streaming Genie conversational turns, persisted chat history, and turn status
- `suggestions_router`: Contextual quick-prompt suggestions
- `voice_router`:
  - `POST /api/v1/voice/transcribe` — Sarvam AI STT (`saaras:v4`, mode `transcribe`)
  - `POST /api/v1/voice/speak` — Sarvam AI TTS (`bulbul:v3`, speaker `shubh`)

### Customer Support & Refunds (`backend/src/twiggy/api/v1/support.py`)
- `POST /api/v1/support/tickets` — Create a support ticket (**`order_id` is strictly required**; returns `422` if omitted)
- `GET /api/v1/support/tickets` — List authenticated user's support tickets
- `GET /api/v1/support/orders/{order_id}/refund` — Get simulated 4-step refund timeline for a cancelled order (`CANCELLED -> VERIFIED (20s) -> INITIATED (40s) -> CREDITED (60s)`)
