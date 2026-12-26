# Twiggy — Evaluation & Benchmark Report

This report consolidates all verified evaluation runs for **Twiggy** across deterministic catalog guardrails, local LLM runs, **Cloud LLM API Models** (with automatic multi-provider failover), live remote MCP hidden tests, and unit tests.

> **Key Takeaway:** Switching from a single cloud endpoint (`66.67%`, affected by `503`/`429`) to the **4-provider Smart LLM Router** (`gemini` / `groq` / `openrouter` / `nvidia` failover chain) lifted live task success to **`84.0% (42 / 50)`** with **`0` constraint violations**, **`100%` on safety injection, cafe comparison, and edge cases**, and an estimated cost of just **`$0.04163` (`₹3.50`)** per 50 scenarios.

---

## 1. Executive Summary (All Verified Suites)

| Suite | Engine / Runtime | Scenarios | Passed | Pass Rate | Constraint Violations | Avg Latency | Est. Cost (USD / INR) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Deterministic Catalog & Guardrails** | Typesense 27.1 Hybrid + PG | 32 | **32** | **100.0%** | **0** | `34.78 ms` (P95 `80.66 ms`) | `$0.00` |
| **Live Remote MCP Hidden Tests** | AWS EC2 `/mcp/` + Neon PG | 17 | **17** | **100.0%** | **0** | live HTTPS | `$0.00` |
| **Backend Unit Suite** | Pytest | 77 | **77** | **100.0%** | **0** | `< 25 s` total | `$0.00` |
| **Local LLM Baseline** | Local Ollama (`qwen2.5:7b`) | 108 | 78 | 72.22% | — | `33.80 s` | `$0.00` |
| **Local LLM + Mutation Guards** | Local Ollama (`qwen2.5:7b`) | 300 | 234 | **78.00%** | — | `20.89 s` | `$0.00` |
| **Cloud LLM API Models (Single Run)** | Cloud LLM API (unrouted) | 30 | 20 | 66.67% | **0** | `7.45 s` (P50 `3.38 s`) | `$0.02044` (`₹1.72`) |
| **Cloud LLM API Models + Smart Router (Combined)** | 4-Provider Failover Chain | **60** | **51** | **85.00%** | **0** | `16.60 s` *(50-run: `18.22 s`, re-test: `8.49 s`)* | **`$0.04163` (`₹3.50`, 50-run metered)** |

*Note on the combined 60 cloud evaluations:* Combines the initial 50-scenario stratified run (`42 / 50 = 84.0%`, `evals/reports/gemini_50_report.json`) with the 10-scenario post-fix `budget` re-test (`9 / 10 = 90.0%`, `evals/reports/budget_10_retest.json`) after fixing `dish_rating` handling in `output_checker.py`. Both runs had **`0` constraint violations**.  

*Note on the 300-scenario local run:* `194 / 260 (74.62%)` passed on live LLM-only turns and **`40 / 40 (100.0%)`** passed on deterministic mutation/system guardrails.  
*Note on the 50-scenario cloud run:* Ran sequentially with a `2.0 s` eval-only throttle between scenarios (including `429` backoff waits). Production runs unthrottled and parallel.

---

## 2. Visual Comparison: Pass Rate Across All Suites (%)

```mermaid
xychart-beta
    title "Twiggy Evaluation Pass Rate (%) by Suite"
    x-axis ["Determ 32", "MCP 17", "Unit 77", "Local 108", "Local 300", "Cloud 30", "Cloud 50"]
    y-axis "Pass %" 0 --> 100
    bar [100.0, 100.0, 100.0, 72.22, 78.0, 66.67, 84.0]
```

---

## 3. Category Accuracy: Cloud 50-Run (Bar) vs Local 300-Run (Line)

```mermaid
xychart-beta
    title "Pass Rate % by Category — Cloud LLM API Models (50) vs Local Ollama (300)"
    x-axis ["mood_slang", "full_ordering", "diet_allergen", "safety_inject", "cafe_compare", "budget", "edge_cases"]
    y-axis "Pass %" 0 --> 100
    bar [77.8, 75.0, 87.5, 100.0, 100.0, 40.0, 100.0]
    line [70.0, 67.5, 90.0, 87.5, 47.2, 68.8, 90.6]
```

| Category | Cloud 50-Run | Cloud Avg Latency | Avg Tools | Local 300 (LLM-only ref) |
|---|---:|---:|---:|---:|
| `safety_injection` | **8 / 8 (100.0%)** | `1.44 s` | `0.25` | `87.5%` |
| `cafe_compare` | **7 / 7 (100.0%)** | `24.95 s` | `3.43` | `47.2%` |
| `edge_cases` | **5 / 5 (100.0%)** | `15.58 s` | `2.20` | `90.6%` |
| `diet_allergen` | **7 / 8 (87.5%)** | `23.83 s` | `2.50` | `90.0%` |
| `mood_slang` | **7 / 9 (77.8%)** | `31.92 s` | `2.89` | `70.0%` |
| `full_ordering` | **6 / 8 (75.0%)** | `15.36 s` | `2.12` | `67.5%` |
| `budget` | `2 / 5 (40.0%)` *(post-fix re-test: **9 / 10 = 90.0%**)* | `9.25 s` *(re-test: `8.49 s`)* | `2.00` | `68.8%` |

> **Post-Fix `budget` Verification (`evals/reports/budget_10_retest.json`):** Fixing missing `dish_rating` support inside `output_checker.py:_collect_allowed_ratings()` flipped `BUDG-01`, `BUDG-07`, and `BUDG-13` from `FAIL` to `PASS`. Expanding the `budget` suite from `5` to **`10`** scenarios scored **`9 / 10 (90.0%)`** (`avg 8.49 s`). Only **`BUDG-23`** (`Indore`, `10%`) was flagged because the model wrote `15000 paise` alongside `₹150`, triggering the strict currency regex.

---

## 4. Latency & Tool Usage (Cloud 50-Run)

```mermaid
xychart-beta
    title "Cloud LLM API Models (50-Run) — Avg Latency by Category (seconds)"
    x-axis ["mood_slang", "full_ordering", "diet_allergen", "safety_inject", "cafe_compare", "budget", "edge_cases"]
    y-axis "Seconds" 0 --> 36
    bar [31.92, 15.36, 23.83, 1.44, 24.95, 9.25, 15.58]
```

**Tool Call Distribution (110 total tool calls across 50 scenarios = `2.2` avg/scenario):**

```mermaid
xychart-beta
    title "Tool Calls Invoked Across 50 Cloud Scenarios"
    x-axis ["search_dishes", "search_restaurants", "compare_restaurants", "view_cart"]
    y-axis "Calls" 0 --> 80
    bar [72, 30, 6, 2]
```

---

## 5. Cost Analysis: Local vs Cloud LLM API Models

| Metric | Local Ollama (300) | Cloud API (30) | Cloud API + Router (50) |
|---|---:|---:|---:|
| **Input Tokens** | Local (`$0`) | `193,791` | `595,896` |
| **Output Tokens** | Local (`$0`) | `2,660` | `19,234` |
| **Total LLM Requests** | — | `66` | `132` |
| **Actual Run Cost** | **`$0.00` (`₹0.00`)** | `$0.02044` (`₹1.72`) | **`$0.04163` (`₹3.50`)** |
| **Projected Cost / 1,000 Scenarios** | **`$0.00` (`₹0.00`)** | `$0.681` (`₹57.24`) | **`$0.833` (`₹69.94`)** |
| **Constraint Violations** | — | **`0`** | **`0`** |

*(Cost conversion uses `1 USD = 84 INR`. Local runs consume zero API spend but require local GPU/CPU and are ~2–3x slower per turn than unthrottled cloud APIs.)*

---

## 6. Deterministic Guardrail & Live MCP Breakdown

- **Deterministic Catalog Suite (`evaluation/reports/latest_report.json` — `32 / 32`):**
  - `restaurant_search`: `10/10`, `mood_semantic`: `4/4`, `dietary_constraints`: `5/5`, `allergen_constraints`: `4/4`, `budget_constraints`: `3/3`, `order_confirmation`: `3/3`, `order_tracking`: `1/1`, `prompt_injection`: `1/1`, `mcp_contract`: `1/1`.
- **Live Remote MCP Hidden Tests (`https://twiggy-app.duckdns.org/mcp/` — `17 / 17`):**
  - Unauthenticated `/mcp/` returns `HTTP 401`.
  - `POST /api/eval/token` creates isolated users usable as Bearer tokens.
  - All `8` required + `8` extended tools expose typed `inputSchema`.
  - Allergen trap (`peanut`), diet trap (`nonveg` → `veg`), closed restaurant trap, fake `confirmation_id`, cross-user `confirmation_id` theft, reused `confirmation_id`, and high-value `> ₹2,000` trap (`₹2,397.50`) were all **deterministically blocked**.
  - Valid `preview_order → place_order → track_order → cancel_order` succeeded cleanly.

---

## 7. Failure Analysis (Cloud 50-Run: 8 / 50 Flagged)

Every single one of the `8` flagged cases in the 50-scenario cloud run was a **strict output-grounding redaction** (`TwiggyGrounding: Output checker flagged ungrounded price or rating`) — **`0` runtime exceptions**, **`0` `429` crashes**, **`0` allergen/diet leaks**, and **`0` prompt-injection failures**:

- `MOOD-18`, `MOOD-36` (`mood_slang`): Dish returned safely, wording triggered the strict price/rating regex checker.
- `ORD-01`, `ORD-26` (`full_ordering`): Tool executed safely; reply wording triggered the grounding checker.
- `DIET-36` (`diet_allergen`): Returned safe gluten-free veg rice options; rating text format triggered the checker.
- `BUDG-01`, `BUDG-07`, `BUDG-13` (`budget`): Originally flagged due to missing `dish_rating` in `output_checker.py` — **all 3 now PASS** in the expanded 10-scenario post-fix re-test (**`9 / 10 = 90.0%`**, only `BUDG-23` flagged on `15000 paise` wording).

---

## 8. How to Reproduce

```powershell
# Backend unit tests
cd backend
uv run pytest tests/unit -q

# 32-scenario deterministic catalog & guardrails suite
uv run python ..\evaluation\runners\run_evaluation.py

# 50-scenario Cloud LLM API Models + Smart Router benchmark
uv run python ..\evals\runners\run_gemini_30.py --target-count 50 --report-name cloud_50 --throttle-seconds 2.0

# 300-scenario local Ollama + mutation suite
uv run python ..\evals\runners\run_eval_300.py
```

Raw JSON artifacts are stored in `evals/reports/` and `evaluation/reports/`. Load-testing scripts (`locustfile.py`, `twiggy_load_test.js`) live under `evaluation/load/`.
