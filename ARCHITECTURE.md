# Twiggy V1 — System Architecture

Twiggy V1 is designed as a **modular monolith** in Python (FastAPI) paired with a **Next.js 15** web client, an authenticated **Streamable HTTP MCP server**, a **Pydantic AI** conversational agent (**Genie**), and an event-driven **Kafka worker**.

## 1. High-Level Topology

```mermaid
flowchart TB
    subgraph ClientLayer ["Client Layer"]
        WEB["Next.js 15 Web App<br/>React 19 · Tailwind CSS v4"]
        EXT["External MCP Clients<br/>Claude · Cursor · MCP Inspector"]
    end

    subgraph BackendLayer ["Backend Layer (FastAPI :8000)"]
        REST["REST API (/api/v1/*)<br/>Auth · Catalog · Cart · Orders · Support · Voice"]
        MCP["MCP Server (/mcp/)<br/>Streamable HTTP · Bearer JWT"]
        GENIE["Genie Agent (Pydantic AI)<br/>Smart 4-Provider LLM Router"]
        GUARD["Guardrails Engine<br/>Diet · Allergen · Confirmation · UPI Check"]
        SVC["Domain Services<br/>Cart · Orders · Payments · Support · Catalog"]
    end

    subgraph DataLayer ["Data & Messaging Layer"]
        PG[("PostgreSQL 16<br/>Source of Truth + Outbox")]
        TS[("Typesense 27.1<br/>Keyword + Hybrid Vector")]
        RD[("Redis 7<br/>Rate Limit & Cache")]
        KF[["Apache Kafka<br/>twiggy.order.events"]]
    end

    subgraph WorkerLayer ["Async Worker Layer"]
        WK["twiggy_worker<br/>Order Status Simulator"]
    end

    WEB --> REST
    WEB --> GENIE
    EXT --> MCP
    REST --> SVC
    MCP --> SVC
    GENIE --> SVC
    SVC --> GUARD
    SVC --> PG
    SVC --> TS
    REST --> RD
    PG -->|Outbox Relay| KF
    KF --> WK
    WK --> PG
```

## 2. Repository Structure

| Path | Responsibility |
|---|---|
| `backend/src/twiggy/api/v1/` | FastAPI routers aggregated in `router.py` |
| `backend/src/twiggy/modules/auth/` | Signup, login, JWT creation/verification |
| `backend/src/twiggy/modules/catalog/` | Restaurant search, strict dietary filtering, menus, recommendations |
| `backend/src/twiggy/modules/cart/` | Multi-restaurant cart grouping (`CartRestaurantGroup`) |
| `backend/src/twiggy/modules/orders/` | Atomic multi-restaurant checkout, `preview_order`, `place_order`, cancel, track |
| `backend/src/twiggy/modules/guardrails/` | Hard allergen blocks, diet checks with explicit `override_diet` |
| `backend/src/twiggy/modules/support/` | Order-linked support tickets & 4-step simulated refund timeline |
| `backend/src/twiggy/modules/genie/` | Pydantic AI agent, 4-provider router, instructions, output sanitizer |
| `backend/src/twiggy/modules/mcp/` | Remote Streamable HTTP MCP server (`16` total tools) |
| `backend/src/twiggy/database/models/` | SQLAlchemy 2.x async ORM models (`14` entities) |
| `backend/alembic/versions/` | Database migrations through `009_support_tickets` |
| `worker/src/twiggy_worker/` | Kafka consumer & outbox-backed order status simulator |
| `frontend/src/app/` | Next.js App Router pages (`/`, `/search`, `/genie`, `/cart`, `/payment`, `/orders`, `/support`, `/profile`, `/about`, `/legal/*`) |
| `frontend/src/components/genie/` | `GenieChatProvider`, `FloatingGenie`, interactive `genie-cards.tsx` |
| `evals/` & `evaluation/` | 30/108/300-scenario eval suites, DeepEval metrics, Langfuse tracing, Locust/k6 load tests |

## 3. Core Database Entities (`backend/src/twiggy/database/models/`)

1. **`User`** — Auth credentials, default city, coordinates, address, `diet`, `allergens`, `budget_paise`.
2. **`Restaurant`** — City, locality, coordinates, cuisine tags, `is_veg_only`, `is_jain_friendly`, rating, delivery time, price for two.
3. **`MenuItem`** — Restaurant FK, price (paise), `diet_type` (`veg`, `jain`, `eggetarian`, `nonveg`), `is_jain_friendly`, spice level, allergens, availability.
4. **`Cart` & `CartItem`** — One cart per user; each `CartItem` carries `restaurant_id` FK so multiple kitchens coexist in one cart.
5. **`OrderConfirmation`** — Single-use expiring (`600s` TTL) confirmation tokens bound to cart version.
6. **`Order` & `OrderItem`** — One independent order per kitchen; multi-restaurant checkouts share a `checkout_group_id` UUID.
7. **`OrderEvent`** — Append-only status transition history per order.
8. **`Payment`** — Payment mode (`cod` / `online`), status, and payment link metadata.
9. **`OutboxEvent`** — Transactional outbox rows drained to Apache Kafka (`twiggy.order.events`).
10. **`SupportTicket`** — Unique `TWG-SUP-...` ticket code, **required** `order_id` FK (`NOT NULL`), category, description, status.
11. **`GenieMessage`** — Persistent per-user chat history.
12. **`ToolCallAuditLog`** — Audit records of agent/MCP tool calls.

*Latest Alembic head:* `009_support_tickets` (following `008_multi_restaurant_cart`).

## 4. Key Architectural Flows

### 4.1 Multi-Restaurant Single-Cart Checkout
- Users add items from any number of kitchens without `409` mismatch errors.
- `CartService.view_cart()` returns items grouped by restaurant (`groups: list[CartRestaurantGroup]`).
- `OrderService.preview_order()` computes separate delivery fee, GST, and ETA per kitchen and issues a confirmation token.
- `OrderService.place_order()` atomically creates one `Order` per restaurant sharing `checkout_group_id` and returns `sibling_order_ids`.

### 4.2 Event-Driven Order Lifecycle (Outbox + Kafka)
- Placing an order writes `OutboxEvent` rows inside the same PostgreSQL transaction as the `Order`.
- The relay publishes events to Kafka topic `twiggy.order.events`.
- `twiggy_worker` (consumer group `twiggy-order-simulator`) advances orders through `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`.
- On `CANCELLED` orders, `SupportService` computes a deterministic 4-step simulated refund timeline (`CANCELLED -> VERIFIED -> INITIATED -> CREDITED`) with mock `REF-...` IDs.

### 4.3 Hybrid Search Pipeline
- Structured queries and strict diet filters (`veg`, `jain` strictly `diet_type == 'jain'`, `eggetarian`, `nonveg`) hit PostgreSQL and Typesense keyword indexes.
- Natural-language mood queries fall back to Typesense 27.1 `twiggy_restaurants_hybrid` (`ts/all-MiniLM-L12-v2` embeddings) while keeping all hard dietary, budget, city, and rating filters enforced.

### 4.4 Genie Smart LLM Router
- Configured through `LLM_ROUTER_CHAIN` in `backend/.env` (for example: `gemini`, `groq`, `openrouter`, `nvidia`).
- In-memory circuit breaker (`backend/src/twiggy/modules/genie/provider.py`) puts providers into cooldown for `60s` on `429`/quota errors and `30s` on `5xx`/timeouts.
- Requests run with `max_retries=0` and explicit per-provider float timeouts so slow/failing upstreams fail over quickly.

## 5. Frontend State Architecture
- `GenieChatProvider` (`frontend/src/components/genie/genie-chat-provider.tsx`) wraps the app inside `app/layout.tsx`.
- Active streaming requests continue uninterrupted when users minimize the popup or navigate between routes.
- Shared `cartQtyMap` keeps quantity steppers synchronized across Genie dish cards and the cart.
- `frontend/src/lib/eta.ts` centralizes countdown calculations from `estimated_delivery_minutes`.
- Live delivery maps appear on individual `/orders/[orderId]` pages while active, and are hidden on `DELIVERED` or `CANCELLED` orders.
