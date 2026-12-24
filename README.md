# Twiggy V1

AI Agent-Based Food Ordering Platform built as a Python modular monolith with an authenticated Streamable HTTP MCP server, Pydantic AI conversational assistant (Genie), and event-driven background worker.

**Project Owner / Author / Maintainer:** Aayush Dubey

## Architecture

- **Web App (`frontend/`):** Next.js, React, TypeScript, Tailwind CSS
- **Backend & MCP (`backend/`):** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, Pydantic AI, Official MCP Python SDK (`/mcp`)
- **Background Worker (`worker/`):** Kafka consumer and order status simulator using a PostgreSQL outbox
- **Data & Infrastructure:** PostgreSQL (source of truth), Typesense (search projection), Redis (cache and rate limiting), Apache Kafka (async events)

## Local Setup

1. Copy environment files:

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

2. Ensure Python 3.12+ is available on `PATH` (or install via `uv`):

```powershell
uv python install 3.12
```

3. Install backend dependencies:

```powershell
cd backend
uv sync
```

4. Install frontend dependencies:

```powershell
cd ..\frontend
npm install
```

5. Start infrastructure services:

```powershell
cd ..
docker compose up -d postgres redis typesense kafka
```

6. Run backend checks and server:

```powershell
cd backend
uv run ruff check src tests
uv run mypy src
uv run uvicorn twiggy.main:app --reload --host 0.0.0.0 --port 8000
```

7. Run frontend checks and dev server:

```powershell
cd ..\frontend
npm run lint
npm run typecheck
npm run dev
```

## LLM Provider Configuration

Twiggy Genie supports zero-code provider switching through `backend/.env`:

| Mode | `LLM_PROVIDER` | `LLM_MODEL` | Required Env Var |
|---|---|---|---|
| Local default | `ollama` | `qwen2.5:7b` | `OLLAMA_BASE_URL=http://localhost:11434/v1` |
| Deploy (Gemini) | `gemini` | `gemini-2.5-flash` | `GEMINI_API_KEY` |
| Deploy (Groq) | `groq` | `llama-3.3-70b-versatile` | `GROQ_API_KEY` |
| Deploy (OpenAI) | `openai` | `gpt-4o-mini` | `OPENAI_API_KEY` |

## Search & Hybrid Vector Indexing

Exact searches run on PostgreSQL / Typesense keyword indexes (`~13ms`). Natural-language mood queries fall back automatically to `twiggy_restaurants_hybrid` (Typesense 27.1 built-in `ts/all-MiniLM-L12-v2` embeddings) while keeping all hard diet, budget, rating, open-status, and city filters enforced.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\search\setup_hybrid_search.ps1
```

## MCP Server & Evaluation Contract

- **Streamable HTTP endpoint:** `POST /mcp/` (Bearer JWT required, `stateless_http=True`)
- **Required 8 tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **Extended tools (+8):** `get_user_address`, `search_dishes`, `get_offers`, `get_recommendations`, `update_cart`, `clear_cart`, `get_order_history`, `get_payment_status`
- **Evaluation token endpoint:** `POST /api/eval/token`

### How to get a test Bearer token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Prayagraj","budget":500}'
```

Response:

```json
{"token": "<jwt-bearer-token>"}
```

Pass it as `Authorization: Bearer <jwt-bearer-token>` when connecting MCP Inspector, Claude Desktop, or Cursor to `http://localhost:8000/mcp/` (or your deployed HTTPS `/mcp/` URL).

### Optional Voice (Sarvam AI)

Add `SARVAM_API_KEY` to `backend/.env` to enable Sarvam AI speech-to-text (`saarika:v2.5`) and text-to-speech (`bulbul:v2`) on `/api/v1/voice/transcribe` and `/api/v1/voice/speak`. Without the key, Genie automatically falls back to browser Web Speech APIs.

## Verification & Quality Checks

```powershell
# Live API + Guardrails + MCP check (20/20 verified)
powershell -ExecutionPolicy Bypass -File .\scripts\verification\run_live_verification.ps1

# Static checks & unit tests
cd backend
uv run ruff check src tests ..\worker\src
uv run mypy src
uv run pytest tests/unit

# 30-scenario baseline evaluation suite
uv run python ..\evaluation\runners\run_evaluation.py

# 300-scenario LLM + mutation evaluation suite
uv run python ..\evals\runners\run_eval_300.py
```

## Health Endpoints

- Backend liveness: `GET http://localhost:8000/health/live`
- Backend readiness: `GET http://localhost:8000/health/ready`
- Backend versioned liveness: `GET http://localhost:8000/api/v1/health/live`
- Frontend health: `GET http://localhost:3000/api/health`

## Documentation

- Master Plan: `plan.md`
- Completion Tracker: `completion.md`
- Architecture: `ARCHITECTURE.md`
- Deployment Guide: `DEPLOYMENT.md`
- Coding Standards & Governance: `.agent/`

## Evaluation Results

### 1. Deterministic Catalog & Guardrails (30 Scenarios)

Measured directly against PostgreSQL (`1,320` restaurants, `33,000` dishes), Typesense 27.1 (`1,320` hybrid docs), FastAPI, and `/mcp/`:

| Metric | Keyword Only (Baseline) | Typesense Hybrid Vector |
|---|---:|---:|
| Total scenarios | 30 | 30 |
| Passed | 26 (86.67%) | **30 (100.0%)** |
| Failed | 4 (`MOOD-01..04`) | **0** |
| Constraint violations | 0 | **0** |
| Avg latency | 13.14 ms (p95=38.36 ms) | 17.72 ms (p95=92.13 ms) |
| Avg tool calls | 0.73 | 0.73 |
| Estimated LLM cost | $0.0 | $0.0 |

Raw report: `evaluation/reports/latest_report.json`.

### 2. End-to-End LLM Agent Suite (300 Scenarios, Local Ollama)

Measured with `ollama:qwen2.5:7b` (`EVAL_300_REPORT.md`):

| Metric | 108 Baseline | 300-Scenario Run |
|---|---:|---:|
| Overall pass rate | 72.22% | **78.0% (234/300)** |
| LLM-only pass rate | 72.22% | 74.62% (194/260) |
| Mutation / System Failure guards | N/A | **100.0% (40/40)** |
| Avg LLM latency (local 7B) | — | 24.11 s |
| Cloud Gemini cost | Pending API key | Re-run with `LLM_PROVIDER=gemini` |

Raw report: `evals/reports/eval_300_report.json`.
