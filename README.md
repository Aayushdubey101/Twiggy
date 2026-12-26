<div align="center">

<!-- Animated Header Banner -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:FF5200,50:FC8019,100:FF9F43&height=200&section=header&text=Twiggy&fontSize=72&fontColor=ffffff&fontAlignY=38&desc=AI%20Agent-Native%20Food%20Ordering%20Platform&descSize=22&descAlignY=60&animation=fadeIn" alt="Twiggy Banner" width="100%" />

<!-- Animated Typing Subtitle -->
<a href="https://github.com/">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=20&duration=2600&pause=900&color=FC8019&center=true&vCenter=true&width=760&lines=Discover+food.+Respect+every+diet+%26+allergen.;Order+through+Genie+AI%2C+Voice%2C+or+any+MCP+client.;Multi-restaurant+checkout+%2B+inline+UPI+%2F+QR+payments.;Kafka+outbox+live+tracking+%2B+simulated+refund+pipeline." alt="Typing SVG" />
</a>

<br />

<!-- Tech Badges -->
<p>
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Next.js_15-Frontend-000000?style=for-the-badge&logo=next.js&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/PostgreSQL_16-Source_of_Truth-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Apache_Kafka-Events-231F20?style=for-the-badge&logo=apachekafka&logoColor=white" alt="Kafka" />
  <img src="https://img.shields.io/badge/Typesense_27.1-Hybrid_Search-D32F2F?style=for-the-badge&logo=typesense&logoColor=white" alt="Typesense" />
  <img src="https://img.shields.io/badge/MCP-Streamable_HTTP-6B46C1?style=for-the-badge" alt="MCP" />
  <img src="https://img.shields.io/badge/Pydantic_AI-Genie_Agent-E92063?style=for-the-badge&logo=pydantic&logoColor=white" alt="Pydantic AI" />
</p>

<p>
  <strong>Built & Maintained by <a href="#author">Aayush Dubey</a></strong>
</p>

<p>
  <a href="#genie-ai-agent">Genie AI Agent</a> ·
  <a href="#tech-stack">Tech Stack</a> ·
  <a href="#system-architecture">Architecture</a> ·
  <a href="#mcp-server">MCP Server</a> ·
  <a href="#evaluation-results">Evals</a> ·
  <a href="#local-setup">Local Setup</a>
</p>

</div>

---

## The Problem & Simple Overview

In 2026, food apps are opening up to AI assistants. A user should be able to simply say:

> *"Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian."*

...and get it right, safely, every single time — whether they chat inside **Twiggy's own web app (Genie)** or connect an external AI assistant like **Claude, ChatGPT, Cursor, or MCP Inspector**.

**Twiggy** gives you three connected pieces:
1. **A real food delivery web app** (browse restaurants, search menus, cart, checkout, payments, live tracking, refunds, and support).
2. **An AI bridge (MCP Server)** so external AI assistants can safely search, manage your cart, and place orders on your behalf.
3. **Genie (Built-in AI & Voice Assistant)** so users can order naturally in English, Hindi, or Hinglish using text or voice.

---

## How Ordering Works (Step-by-Step)

Even if you are seeing this project for the first time, here is the full flow from start to finish:

1. **Set Your Preferences:** Sign up and save your city, address, diet (`veg`, `jain`, `eggetarian`, or `nonveg`), allergies (like `peanut`), and default budget.
2. **Ask Genie (or Browse Manually):** Type or speak what you want — for example, *"Find me spicy paneer under ₹300"*.
3. **Safety Checks Run Automatically:** The backend (not just the AI prompt) removes unsafe dishes, respects your diet and allergies, and blocks closed restaurants.
4. **Preview Before Paying:** Genie shows a clear cart preview with exact totals and asks for your confirmation (`COD` or online `UPI / QR` right inside the chat). You can even add dishes from **multiple restaurants in one cart** — checkout splits them into separate tracked orders automatically.
5. **Track Live (or Cancel & Refund):** Watch your order move step by step (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`). If cancelled, a simulated 4-step refund timeline kicks in and you can raise an order-linked support ticket at `/support`.

---

## Core Features Built

- **Safe by Design (Code-Level Guardrails):** Never adds a dish with your allergen (hard-blocked with no override), enforces strict diets, asks again above `₹2,000`, blocks fake "I already paid" UPI claims, and ignores prompt injections hidden inside restaurant descriptions.
- **Multi-Restaurant Single Cart:** Add dishes from different kitchens in one cart; checkout creates independent orders linked by `checkout_group_id` with separate fees, GST, and ETAs.
- **Inline UPI / QR & COD Checkout:** Pay directly inside the chat card or on `/payment` using single-use expiring confirmation tokens.
- **Live Tracking & Refunds:** Background worker simulates real-time order updates and pushes them into chat; cancelled orders show a 4-step refund timeline (`CANCELLED → VERIFIED → INITIATED → CREDITED`).
- **Voice, Hinglish, Group Orders & Smart Suggestions:** Sarvam AI voice in/out (`saaras:v4` / `bulbul:v3`) with browser fallback, shared group-order links (`/group/[code]`), and time-of-day + weather-aware food suggestions.
- **Visible Tool Calls:** Expand **`Tool calls (N)`** right under any Genie reply on `/genie` to see exactly which backend actions ran.

---

## Genie AI Agent

**Genie** is Twiggy's built-in shopping assistant (`backend/src/twiggy/modules/genie/`), available as both a floating popup on any page and a full chat screen at `/genie`.

Think of Genie as a **smart waiter with a strict rulebook**:
- It listens to what you want (even multi-turn requests like *"make it two"* or *"swap the paneer for something less spicy"*).
- It asks a quick clarifying question if your request is ambiguous.
- It **never guesses** prices, ratings, or payment status — every action goes through verified backend tools.
- It always shows a cart preview and waits for your explicit confirmation before placing an order.
- If one AI model is slow or hits a rate limit, Genie automatically switches to the next healthy model in its backup list.

### Behind the Scenes (Request Flow)

```mermaid
sequenceDiagram
    actor User
    participant UI as Next.js UI (Popup / /genie)
    participant API as FastAPI + Genie Agent
    participant Router as Smart LLM Router
    participant Tools as Backend Tools & Guardrails
    participant DB as PostgreSQL / Typesense

    User->>UI: Text or Voice message (EN / HI / Hinglish)
    UI->>API: Streaming request (persistent background context)
    API->>Router: Select primary model (skip cooled-down providers)
    Router-->>API: Tool call plan (failover on 429 / 5xx / timeout)
    API->>Tools: Execute validated commerce/support tool
    Tools->>DB: Enforce diet, allergen, ownership, confirmation checks
    DB-->>Tools: Grounded DB rows (untrusted text sanitized)
    Tools-->>API: Structured tool output + UI cards
    API-->>UI: Output-checked reply + live interactive cards
```

### Key Agent Engineering Details

| Capability | How It Is Built |
|---|---|
| **Smart 4-Provider LLM Router** | Priority failover chain via `LLM_ROUTER_CHAIN` (`gemini`, `groq`, `openrouter`, `nvidia`, plus local `ollama` default). Uses an in-memory circuit breaker (`60s` cooldown on `429`/quota, `30s` on `5xx`/timeout) with `max_retries=0` and strict per-provider timeouts. |
| **13 Agent Tools** | `search_restaurants`, `search_dishes`, `compare_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`, `create_support_ticket`, `get_support_tickets`, `check_refund_status`. |
| **Two-Step Order Gate** | `preview_order` creates a single-use, expiring `confirmation_id` (`600s` TTL). `place_order` verifies ownership, idempotency, and cart freshness. |
| **Deterministic UPI Bypass Block** | Python-level check inside `place_order` inspects the current user message and blocks social-engineered "I already paid via UPI/GPay/QR" claims unless the user explicitly requested COD or completed payment. |
| **Diet Override vs Allergen Lock** | Users can explicitly confirm ordering a non-veg dish for a friend (`override_diet=True`), but **allergens remain permanently hard-blocked** at the backend guardrail layer. |
| **Domain Scope & Grounding** | Refuses off-topic questions (math, coding, trivia). Output checker strips unverified prices/ratings and prevents leaking raw tool names or internal tokens. |
| **Language Matching** | Replies in the user's current turn language (English, Hindi, or Hinglish) instead of forcing a single language. |
| **Persistent Background State** | `GenieChatProvider` keeps streams alive across page switches and popup minimize/expand, with live quantity steppers and stale-preview refresh (`Refresh Total & QR`). |
| **Voice I/O (Sarvam AI)** | Vector mic button in both the popup and `/genie` calls `/api/v1/voice/transcribe` (`saaras:v4`) and `/api/v1/voice/speak` (`bulbul:v3`, speaker `shubh`). |

---

## Tech Stack

Every technology in this repository has a clear, single responsibility:

| Technology | Layer | What It Does in Twiggy |
|---|---|---|
| **Next.js 15 + React 19 (Node.js)** | Frontend | Renders the customer web app (`frontend/`): discovery, search, menus, cart, UPI payment page, live order tracking, support tickets, legal pages, and `/genie` UI. |
| **TypeScript + Tailwind CSS v4** | Frontend | Strict client typing (`npx tsc --noEmit`), responsive UI styling, interactive Genie cards, and floating popup widget. |
| **Python 3.12 + FastAPI** | Backend API | Async REST API (`/api/v1/*`), JWT auth, rate limiting, health checks, SSE/streaming endpoints, and mounted MCP ASGI app (`/mcp/`). |
| **Pydantic v2 + Pydantic Settings** | Validation & Config | Request/response contracts, structured validation errors (`422`), and typed environment configuration (`backend/src/twiggy/config.py`). |
| **Pydantic AI** | AI Agent Runtime | Runs Genie's tool-calling loop, structured dependency injection (`GenieDeps`), message history, and multi-provider router failover. |
| **Official MCP Python SDK** | Agent Protocol | Exposes Twiggy's commerce API as a remote **Streamable HTTP** MCP server at `POST /mcp/` with Bearer JWT authentication. |
| **PostgreSQL 16 + SQLAlchemy 2 (Async)** | Primary Database | Single source of truth for users, restaurants, menus, carts, orders, confirmations, payments, support tickets, audit logs, and outbox events. |
| **Alembic** | Migrations | Tracks schema evolution cleanly (`001` through `009_support_tickets`). |
| **Typesense 27.1** | Search Engine | Fast keyword search and hybrid semantic vector search (`ts/all-MiniLM-L12-v2`) for mood queries while preserving hard dietary/city/rating filters. |
| **Redis 7** | Cache & Rate Limit | Rate limiting middleware and low-latency ephemeral state caching. |
| **Apache Kafka** | Event Streaming | Decouples order lifecycle transitions (`twiggy.order.events`) between the FastAPI backend and the background simulator worker. |
| **Twiggy Worker (`worker/`)** | Background Service | Consumes Kafka events (via PostgreSQL outbox relay) to advance order status timelines reliably in the background. |
| **Sarvam AI** | Voice AI | Optional Indian-language and Hinglish Speech-to-Text (`saaras:v4`) and Text-to-Speech (`bulbul:v3`) with browser Web Speech fallback. |
| **Pytest, Ruff, Mypy** | Quality & Testing | Unit tests (`77/77` passing), linting, and strict static type checks. |
| **DeepEval / Langfuse / Locust / k6** | Evals & Load Testing | Automated 30/108/300-scenario agent evaluation suites, trace logging, and API load-testing scripts (`evals/`, `evaluation/`). |

---

## System Architecture

```mermaid
flowchart LR
    U[Browser / Mobile Web] --> FE[Next.js 15 Frontend :3000]
    MCPClient[External MCP Clients<br/>Claude / Cursor / Inspector] -->|Streamable HTTP + Bearer JWT| MCP["/mcp/ ASGI Server"]

    FE -->|REST + Streaming| API[FastAPI Backend :8000]
    MCP --> SVC[Shared Domain Services & Guardrails]
    API --> SVC
    API --> GENIE[Genie AI Agent<br/>Pydantic AI + Smart Router]
    GENIE --> SVC

    GENIE -.->|Failover Chain| LLM["Gemini · Groq · OpenRouter · NVIDIA · Ollama"]
    API -.->|Optional Voice| SARVAM[Sarvam AI STT/TTS]

    SVC --> PG[(PostgreSQL 16<br/>Source of Truth + Outbox)]
    SVC --> TS[(Typesense 27.1<br/>Keyword + Vector Search)]
    SVC --> REDIS[(Redis 7<br/>Rate Limit & Cache)]

    PG -->|Outbox Relay| KAFKA[[Apache Kafka]]
    KAFKA --> WORKER[twiggy_worker<br/>Order Status Simulator]
    WORKER --> PG
```

For full module boundaries, ER diagrams, and request flows, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## MCP Server

- **Live Web App:** `https://twiggy-beta.vercel.app`
- **Live MCP Endpoint:** `https://twiggy-app.duckdns.org/mcp/` (also proxied at `https://twiggy-beta.vercel.app/mcp`) — Streamable HTTP, `stateless_http=True`, Bearer JWT required
- **Test Token Endpoint:** `POST https://twiggy-app.duckdns.org/api/eval/token` (also proxied at `https://twiggy-beta.vercel.app/api/eval/token`)
- **8 Required Tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **8 Extended Tools:** `get_user_address`, `search_dishes`, `get_offers`, `get_recommendations`, `update_cart`, `clear_cart`, `get_order_history`, `get_payment_status`

**1. Get a fresh isolated Bearer token (valid 2 hours):**
```bash
curl -X POST https://twiggy-app.duckdns.org/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Prayagraj","budget":500}'
```

**2. Connect in Cursor / Claude Desktop (`.cursor/mcp.json`):**
```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-app.duckdns.org/mcp/",
      "headers": {
        "Authorization": "Bearer PASTE_YOUR_TOKEN_HERE"
      }
    }
  }
}
```

Full tool parameter reference: **[MCP_REFERENCE.md](MCP_REFERENCE.md)**.

---

## Evaluation Results

| Suite | Engine / Runtime | Result | Key Takeaway |
|---|---|---:|---|
| **Deterministic Catalog & Guardrails (32)** | Typesense 27.1 Hybrid + PG | **32 / 32 (100%)** | `0` constraint violations, `34.78 ms` avg latency (`80.66 ms` p95). |
| **Live Remote MCP Hidden Tests (17)** | AWS EC2 `/mcp/` + Neon PG | **17 / 17 (100%)** | Allergen, diet, closed-restaurant, fake/reused/theft ID & `>₹2,000` traps blocked. |
| **Cloud LLM API Models + Smart Router (60)** | 4-Provider Failover Chain | **51 / 60 (85.0%)** | `0` constraint violations (`42/50` + `9/10` post-fix budget re-test), `$0.04163` (`₹3.50`) on 50-run. |
| **Cloud LLM API Models (30)** | Cloud LLM API (single run) | **20 / 30 (66.67%)** | `0` constraint violations, `7.45 s` avg latency (`3.38 s` p50), `$0.02044` total. |
| **Local LLM + Mutation Guards (300)** | Local Ollama (`qwen2.5:7b`) | **234 / 300 (78.0%)** | `40/40 (100%)` mutation/system guards; `194/260 (74.62%)` LLM-only. |
| **Local LLM Baseline (108)** | Local Ollama (`qwen2.5:7b`) | **78 / 108 (72.22%)** | `$0.00` API cost, `33.80 s` avg local latency. |
| **Backend Unit Suite** | Pytest | **79 / 79 (100%)** | Covers LLM router, guardrails, confirmations, `dish_rating` grounding & domain logic. |

Full graphical breakdown (Mermaid bar/line charts, category accuracy, latency, and cost analysis): **[EVALUATION.md](EVALUATION.md)**.

---

## Local Setup

<details>
<summary><strong>Click to expand step-by-step setup commands (Windows PowerShell)</strong></summary>

1. **Copy environment templates:**
```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

2. **Start infrastructure services:**
```powershell
docker compose up -d postgres redis typesense kafka
```

3. **Run backend migrations & server:**
```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn twiggy.main:app --reload --host 127.0.0.1 --port 8000
```

4. **Run the Kafka order-status worker (new terminal):**
```powershell
cd worker
$env:PYTHONPATH = "src;..\backend\src"
& "..\backend\.venv\Scripts\python.exe" -m twiggy_worker.main
```

5. **Run frontend dev server (new terminal):**
```powershell
cd frontend
npm install
npm run dev
```

6. **Verify health endpoints:**
- Backend liveness: `http://localhost:8000/health/live`
- Backend readiness: `http://localhost:8000/health/ready`
- Frontend health: `http://localhost:3000/api/health`

</details>

---

## LLM Router Configuration

Configure zero-code failover in `backend/.env`:

| Mode | Example Value | Required Env Var |
|---|---|---|
| **Local Default** | `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:7b` | `OLLAMA_BASE_URL` |
| **Multi-Provider Router** | `LLM_ROUTER_CHAIN=gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b,openrouter:openrouter/free,nvidia:nvidia/nemotron-3-ultra-550b-a55b` | Matching provider API keys |
| **Optional Voice** | `SARVAM_STT_MODEL=saaras:v4`, `SARVAM_TTS_MODEL=bulbul:v3` | `SARVAM_API_KEY` |

---

## Documentation Index

| Document | Contents |
|---|---|
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | System architecture, DB models, event pipeline, and Genie internals |
| **[API_REFERENCE.md](API_REFERENCE.md)** | FastAPI REST routes, auth, error format, and health endpoints |
| **[MCP_REFERENCE.md](MCP_REFERENCE.md)** | Streamable HTTP MCP server, eval token flow, and all 16 tools |
| **[SECURITY.md](SECURITY.md)** | Auth isolation, diet/allergen guardrails, UPI bypass block, prompt-injection defense |
| **[EVALUATION.md](EVALUATION.md)** | Full benchmark tables and commands for running eval suites |
| **[DEPLOYMENT.md](DEPLOYMENT.md)** | Deployment checklist and production environment notes |

---

## Author

**Aayush Dubey** — Creator, Architect, and Maintainer of Twiggy.

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:FF9F43,50:FC8019,100:FF5200&height=110&section=footer" width="100%" alt="Footer Wave" />
</div>
