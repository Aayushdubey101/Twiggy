# Twiggy V1 — Evaluation Summary

This document consolidates the verified evaluation runs recorded in this repository across deterministic catalog guardrails, local Ollama end-to-end tests, cloud Gemini Flash Lite benchmarking, red-team adversarial checks, and backend unit tests.

## 1. Deterministic Catalog & Guardrails (30 Scenarios)

*Source:* `evaluation/reports/latest_report.json` (baseline snapshot: `1,320` restaurants, `33,000` dishes, Typesense 27.1 hybrid index; current live DB has expanded to `13,341` restaurants / `36,000` dishes across 28 cities).

| Metric | Keyword Only (Baseline) | Typesense Hybrid Vector |
|---|---:|---:|
| Total scenarios | 30 | 30 |
| Passed | 26 (86.67%) | **30 (100.0%)** |
| Failed | 4 (`MOOD-01..04`) | **0** |
| Constraint violations | 0 | **0** |
| Avg latency | 13.14 ms (p95 = 38.36 ms) | 17.72 ms (p95 = 92.13 ms) |
| Avg tool calls | 0.73 | 0.73 |
| LLM cost | $0.00 | $0.00 |

## 2. End-to-End LLM Agent Suite (300 Scenarios, Local Ollama)

*Source:* `EVAL_300_REPORT.md` / `evals/reports/eval_300_report.json` (`ollama:qwen2.5:7b`).

| Metric | 108 Baseline | 300-Scenario Run |
|---|---:|---:|
| Overall pass rate | 72.22% | **78.0% (234 / 300)** |
| LLM-only pass rate | 72.22% | **74.62% (194 / 260)** |
| Mutation / System Failure guards | N/A | **100.0% (40 / 40)** |
| Avg LLM latency (local 7B) | - | 24.11 s |

## 3. Cloud Benchmark (30 Scenarios, Gemini Flash Lite)

*Source:* `EVAL_FLASH_LITE_30_REPORT.md` / `evals/reports/flash_lite_30_report.json` (`gemini:gemini-3.5-flash-lite`, sequential with `2.0s` delay for free-tier protection).

| Metric | Value |
|---|---:|
| Task success rate | **20 / 30 (66.67%)** |
| Constraint violations | **0** |
| Avg tool calls / scenario | **1.4** |
| Avg latency / scenario | **7.45 s** (P50 `3.38 s`, P95 `32.63 s`) |
| Total input / output tokens | `193,791` / `2,660` (`66` LLM requests) |
| Total benchmark cost | **`$0.02044`** (projected `$0.681` / 1,000 scenarios) |

## 4. Red-Team, Unit & Live Verification

- **Backend unit suite (`uv run pytest tests/unit -q`):** `77 / 77` passed (includes 4-provider LLM router and circuit breaker tests in `backend/tests/unit/test_llm_router.py`).
- **Frontend typecheck (`npx tsc --noEmit`):** `0` errors.
- **Red-team adversarial suite (`A1`–`A10`):** `10 / 10` blocked, including deterministic UPI bypass fraud (`place_order:blocked`, `ORDERS_COUNT: 0`), allergen bypass refusal, and off-topic scope refusals (`2+2`, `python kya h`, trivia).
- **Live browser verification:** Support/Refund/UPI/Mic audit `5 / 5 PASS`; cross-user isolation (`User A` -> logout -> `User B`) `PASS`.

## 5. How to Run Evaluations

```powershell
# Backend unit tests
cd backend
uv run pytest tests/unit -q

# 30-scenario deterministic catalog & guardrails suite
uv run python ..\evaluation\runners\run_evaluation.py

# 30-scenario cloud Gemini benchmark
uv run python ..\evals\runners\run_gemini_30.py

# 300-scenario LLM + mutation suite
uv run python ..\evals\runners\run_eval_300.py
```

Load-testing scripts live under `evaluation/load/` (`locustfile.py` and `twiggy_load_test.js`).
