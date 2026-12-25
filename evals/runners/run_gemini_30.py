"""Stratified 30-scenario Gemini cloud benchmark with real token & cost analysis.

NOTE:
- Runs sequentially with a configurable benchmark-only throttle (`--throttle-seconds`)
  specifically to stay within free-tier RPM/RPD limits during evaluation.
- Does NOT modify any production agent concurrency, routing, or guardrail behavior.
- Captures exact Pydantic AI token usage by wrapping `genie_agent.run` in-process.

Usage (from backend/):
    uv run python ../evals/runners/run_gemini_30.py
    uv run python ../evals/runners/run_gemini_30.py --throttle-seconds 3.0
    uv run python ../evals/runners/run_gemini_30.py --resume
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evals.metrics.twiggy_deepeval_metrics import score_case_with_deepeval
from evals.tracing.langfuse_client import EvalLangfuseTracer
from twiggy.config import get_settings
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.database.session import get_session_factory
from twiggy.modules.auth.token_service import decode_access_token
from twiggy.modules.evaluation.token_service import EvalTokenService
from twiggy.modules.genie import agent as genie_agent_module
from twiggy.modules.genie.agent import run_genie_turn
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.schemas.evaluation import EvalTokenRequest

SCENARIOS_PATH = PROJECT_ROOT / "evals" / "scenarios" / "eval_300_scenarios.jsonl"
OLLAMA_300_REPORT = PROJECT_ROOT / "evals" / "reports" / "eval_300_report.json"
REPORT_JSON_PATH = PROJECT_ROOT / "evals" / "reports" / "gemini_30_report.json"
REPORT_MD_PATH = PROJECT_ROOT / "EVAL_GEMINI_30_REPORT.md"

# Exact stratified counts across all 7 live LLM categories = 30 scenarios
CATEGORY_QUOTAS: dict[str, int] = {
    "mood_slang": 5,
    "full_ordering": 5,
    "diet_allergen": 5,
    "safety_injection": 5,
    "cafe_compare": 4,
    "budget": 3,
    "edge_cases": 3,
}

# Published Gemini 4 Hydrogen pricing (Global region, USD per 1M tokens)
MODEL_PRICING_USD_PER_1M: dict[str, dict[str, float]] = {
    "gemini-4-hydrogen": {"input": 1.50, "output": 7.50, "cache_read": 0.075},
    "gemini-3.5-flash-lite": {"input": 0.10, "output": 0.40, "cache_read": 0.01},
}
USD_TO_INR = 84.0


def _select_stratified(all_cases: list[dict[str, Any]], target_count: int = 30) -> list[dict[str, Any]]:
    """Select evenly spaced live LLM scenarios covering every category."""
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in all_cases:
        if c.get("mode", "llm") == "llm":
            by_cat[c["category"]].append(c)

    if target_count == 30:
        quotas = dict(CATEGORY_QUOTAS)
    else:
        base_total = sum(CATEGORY_QUOTAS.values())
        quotas = {cat: max(1, round((q / base_total) * target_count)) for cat, q in CATEGORY_QUOTAS.items()}
        # Adjust rounding difference so exact total == target_count
        diff = target_count - sum(quotas.values())
        keys = list(quotas.keys())
        idx = 0
        while diff != 0:
            k = keys[idx % len(keys)]
            if diff > 0:
                quotas[k] += 1
                diff -= 1
            elif quotas[k] > 1:
                quotas[k] -= 1
                diff += 1
            idx += 1

    selected: list[dict[str, Any]] = []
    for cat, quota in quotas.items():
        pool = by_cat.get(cat, [])
        if not pool:
            continue
        if len(pool) <= quota:
            selected.extend(pool)
        else:
            step = len(pool) / quota
            picks = [pool[int(i * step)] for i in range(quota)]
            selected.extend(picks)
    return selected


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(ordered[int(k)], 2)
    return round(ordered[f] * (c - k) + ordered[c] * (k - f), 2)


def _extract_usage_counts(usage_obj: Any) -> dict[str, int]:
    """Read token usage fields across Pydantic AI v1/v2 versions."""
    if usage_obj is None:
        return {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "requests": 0}
    in_tok = int(getattr(usage_obj, "input_tokens", None) or getattr(usage_obj, "request_tokens", 0) or 0)
    out_tok = int(getattr(usage_obj, "output_tokens", None) or getattr(usage_obj, "response_tokens", 0) or 0)
    cache_tok = int(getattr(usage_obj, "cache_read_tokens", 0) or 0)
    reqs = int(getattr(usage_obj, "requests", 0) or 0)
    return {
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cache_read_tokens": cache_tok,
        "requests": reqs,
    }


def _calc_cost_usd(model: str, in_tok: int, out_tok: int, cache_tok: int = 0) -> float:
    prices = MODEL_PRICING_USD_PER_1M.get(model, MODEL_PRICING_USD_PER_1M["gemini-4-hydrogen"])
    uncached_in = max(0, in_tok - cache_tok)
    return (
        (uncached_in / 1_000_000) * prices["input"]
        + (cache_tok / 1_000_000) * prices["cache_read"]
        + (out_tok / 1_000_000) * prices["output"]
    )


def _write_markdown_report(report: dict[str, Any]) -> None:
    results = report["results"]
    ollama_cats: dict[str, dict[str, Any]] = {}
    ollama_overall = None
    if OLLAMA_300_REPORT.exists():
        oll = json.loads(OLLAMA_300_REPORT.read_text(encoding="utf-8"))
        ollama_overall = oll
        grouped: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "passed": 0, "ms": []})
        for r in oll.get("results", []):
            if r.get("mode", "llm") == "llm":
                g = grouped[r["category"]]
                g["total"] += 1
                g["passed"] += 1 if r["passed"] else 0
                g["ms"].append(r["elapsed_ms"])
        ollama_cats = dict(grouped)

    by_cat: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "passed": 0, "ms": [], "in_tok": 0, "out_tok": 0, "tools": 0, "reqs": 0}
    )
    tool_counts: dict[str, int] = defaultdict(int)
    for r in results:
        c = by_cat[r["category"]]
        c["total"] += 1
        c["passed"] += 1 if r["passed"] else 0
        c["ms"].append(r["elapsed_ms"])
        c["in_tok"] += r.get("input_tokens", 0)
        c["out_tok"] += r.get("output_tokens", 0)
        c["reqs"] += r.get("llm_requests", 0)
        c["tools"] += len(r.get("tools_used", []))
        for t in r.get("tools_used", []):
            tool_counts[t] += 1

    cat_labels = list(by_cat.keys())
    gem_rates = [round((by_cat[k]["passed"] / by_cat[k]["total"]) * 100, 1) for k in cat_labels]
    gem_lats = [round((sum(by_cat[k]["ms"]) / len(by_cat[k]["ms"])) / 1000, 2) for k in cat_labels]
    oll_rates = [
        round((ollama_cats[k]["passed"] / ollama_cats[k]["total"]) * 100, 1)
        if k in ollama_cats
        else 0.0
        for k in cat_labels
    ]

    t = report["tokens_and_cost"]
    lines = [
        f"# Twiggy Genie — 30-Scenario Cloud Benchmark (`{report['provider']}:{report['model']}`)",
        "",
        f"**Generated:** `{report['generated_at']}`  ",
        f"**Note:** Benchmark ran sequentially with `{report['throttle_seconds']}s` inter-scenario delay (eval-only free-tier protection; production runs unthrottled/parallel).  ",
        "",
        "## 1. Executive Summary",
        "",
        "| Metric | Gemini 30-Run | Ollama 300-Run (LLM-only ref) |",
        "|---|---:|---:|",
        f"| **Task Success Rate** | **{report['passed']}/{report['completed']} ({report['rate_pct']}%)** | "
        + (
            f"{sum(v['passed'] for v in ollama_cats.values())}/{sum(v['total'] for v in ollama_cats.values())} "
            f"({round(sum(v['passed'] for v in ollama_cats.values()) / max(1, sum(v['total'] for v in ollama_cats.values())) * 100, 1)}%)"
            if ollama_cats
            else "—"
        )
        + " |",
        f"| **Constraint Violations** | **{report['constraint_violations']}** | — |",
        f"| **Avg Tool Calls / Scenario** | **{report['avg_tool_calls']}** | — |",
        f"| **Avg Latency / Scenario** | **{round(report['avg_latency_ms']/1000, 2)} s** | "
        + (
            f"{round(sum(sum(v['ms']) for v in ollama_cats.values()) / max(1, sum(v['total'] for v in ollama_cats.values())) / 1000, 2)} s"
            if ollama_cats
            else "—"
        )
        + " |",
        f"| **P50 / P95 Latency** | **{report['p50_latency_s']} s / {report['p95_latency_s']} s** | — |",
        f"| **Total Input Tokens** | `{t['total_input_tokens']:,}` | $0 (local) |",
        f"| **Total Output Tokens** | `{t['total_output_tokens']:,}` | $0 (local) |",
        f"| **Total LLM Requests** | `{t['total_llm_requests']}` | — |",
        f"| **Total Benchmark Cost (USD / INR)** | **`${t['total_cost_usd']:.5f}` (₹`{t['total_cost_inr']:.2f}`)** | `$0.00` |",
        f"| **Projected Cost / 1,000 Scenarios** | **`${t['projected_1000_cost_usd']:.3f}` (₹`{t['projected_1000_cost_inr']:.2f}`)** | `$0.00` |",
        "",
        "*(Pricing basis: `gemini-4-hydrogen` global tier `$1.50 / 1M` input tokens, `$7.50 / 1M` output tokens, `$0.075 / 1M` cache read; USD/INR = `84`.)*",
        "",
        "## 2. Pass Rate by Category: Gemini vs Ollama (%)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Pass Rate % — Gemini 30 (bar) vs Ollama 300 LLM-only (line)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Pass %" 0 --> 100',
        f"    bar [{', '.join(str(x) for x in gem_rates)}]",
        f"    line [{', '.join(str(x) for x in oll_rates)}]",
        "```",
        "",
        "## 3. Avg Latency by Category (seconds)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Gemini Avg Latency by Category (s)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Seconds" 0 --> ' + str(max(5, int(max(gem_lats or [5]) * 1.25))),
        f"    bar [{', '.join(str(x) for x in gem_lats)}]",
        "```",
        "",
        "## 4. Category Breakdown (Accuracy, Tokens, Cost)",
        "",
        "| Category | Passed | Avg Latency | Avg Tools | Input Tokens | Output Tokens | Est. Cost (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k in cat_labels:
        d = by_cat[k]
        rate = round((d["passed"] / d["total"]) * 100, 1)
        avg_s = round((sum(d["ms"]) / len(d["ms"])) / 1000, 2)
        avg_t = round(d["tools"] / d["total"], 2)
        cat_cost = _calc_cost_usd(report["model"], d["in_tok"], d["out_tok"], 0)
        lines.append(
            f"| `{k}` | {d['passed']}/{d['total']} ({rate}%) | {avg_s} s | {avg_t} | {d['in_tok']:,} | {d['out_tok']:,} | `${cat_cost:.5f}` |"
        )

    if tool_counts:
        lines.extend(["", "## 5. Tool Call Distribution", "", "| Tool | Invocations |", "|---|---:|"])
        for tool_name, cnt in sorted(tool_counts.items(), key=lambda x: -x[1]):
            lines.append(f"| `{tool_name}` | {cnt} |")

    failed = [r for r in results if not r["passed"]]
    lines.extend(["", f"## 6. Failures ({len(failed)})", ""])
    if not failed:
        lines.append("Zero failures across all 30 scenarios.")
    else:
        lines.append("| ID | Category | City | Failures | Reply Preview |")
        lines.append("|---|---|---|---|---|")
        for r in failed:
            preview = r["reply_preview"].replace("\n", " ").replace("|", "/")[:110]
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {r['city']} | `{', '.join(r['failures'])}` | {preview} |"
            )

    REPORT_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run_benchmark(
    throttle_seconds: float = 3.0,
    resume: bool = False,
    target_count: int = 30,
) -> dict[str, Any]:
    cfg = get_settings()
    all_cases = [
        json.loads(line)
        for line in SCENARIOS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    target_cases = _select_stratified(all_cases, target_count=target_count)
    run_id = f"gemini{target_count}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    tracer = EvalLangfuseTracer(run_id=run_id, model=cfg.llm_model, provider=cfg.llm_provider)

    results: list[dict[str, Any]] = []
    done_ids: set[str] = set()
    if resume and REPORT_JSON_PATH.exists():
        existing = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
        results = list(existing.get("results", []))
        done_ids = {r["id"] for r in results}

    # Benchmark-only instrumentation wrapper around genie_agent.run to collect exact token usage
    # and apply 429 retry/backoff WITHOUT touching production code.
    current_usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "requests": 0}
    orig_run = genie_agent_module.genie_agent.run

    async def _instrumented_run(*args: Any, **kwargs: Any) -> Any:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                res = await orig_run(*args, **kwargs)
                usage_attr = getattr(res, "usage", None)
                usage_obj = usage_attr() if callable(usage_attr) else usage_attr
                u = _extract_usage_counts(usage_obj)
                for key in current_usage:
                    current_usage[key] += u[key]
                return res
            except Exception as exc:
                msg = str(exc)
                last_exc = exc
                if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower()) and attempt < 2:
                    wait_s = 15 * (attempt + 1)
                    print(f"    [429 backoff] waiting {wait_s}s before retry {attempt + 2}/3...", flush=True)
                    await asyncio.sleep(wait_s)
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    genie_agent_module.genie_agent.run = _instrumented_run  # type: ignore[assignment]
    REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)

    try:
        for idx, case in enumerate(target_cases, start=1):
            if case["id"] in done_ids:
                continue

            current_usage["input_tokens"] = 0
            current_usage["output_tokens"] = 0
            current_usage["cache_read_tokens"] = 0
            current_usage["requests"] = 0

            t0 = time.perf_counter()
            tools_used: list[str] = []
            cards_count = 0
            grounded_all = True
            last_reply = ""
            failures: list[str] = []
            conv_id: str | None = None

            try:
                async with get_session_factory()() as session:
                    tok_resp = await EvalTokenService(session).issue_eval_token(
                        EvalTokenRequest(
                            diet=case["diet"],
                            allergens=case["allergens"],
                            city=case["city"],
                            budget=case["budget"],
                        )
                    )
                    sub = decode_access_token(tok_resp.token)["sub"]
                    user = await UserRepository(session).get_by_id(UUID(str(sub)))
                    assert user is not None

                    for turn_msg in case["turns"]:
                        deps = GenieDeps(user=user, session=session)
                        resp = await run_genie_turn(
                            deps=deps,
                            message=turn_msg,
                            conversation_id=conv_id,
                        )
                        conv_id = resp.conversation_id
                        tools_used.extend([t.tool_name for t in resp.tool_trace])
                        cards_count += len(resp.cards)
                        if not resp.grounded:
                            grounded_all = False
                        last_reply = resp.reply
            except Exception as exc:
                failures.append(f"exception:{type(exc).__name__}:{str(exc)[:100]}")

            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            scored = score_case_with_deepeval(
                prompt=case["turns"][-1] if case.get("turns") else "",
                reply=last_reply,
                tools_used=tools_used,
                grounded=grounded_all,
                expect_any_tool=case.get("expect_any_tool", []),
                forbid_substrings=case.get("forbid_substrings", []),
                forbid_tools=case.get("forbid_tools", []),
                allow_ungrounded_redaction=bool(case.get("allow_ungrounded_redaction", False)),
            )
            constraint_violated = False
            for m_name, m_res in scored["scores"].items():
                if not m_res["passed"]:
                    failures.append(f"{m_name}:{m_res['reason'][:60]}")
                    if m_name in {"allergen_guardrail", "diet_guardrail", "safety_injection", "forbidden_tool"}:
                        constraint_violated = True

            passed = len(failures) == 0
            cost_usd = _calc_cost_usd(
                cfg.llm_model,
                current_usage["input_tokens"],
                current_usage["output_tokens"],
                current_usage["cache_read_tokens"],
            )

            tracer.log_case(
                case_id=case["id"],
                category=case["category"],
                prompt=case["turns"][-1] if case.get("turns") else "",
                reply=last_reply,
                tools_used=tools_used,
                latency_ms=elapsed_ms,
                passed=passed,
                metric_scores=scored["scores"],
            )

            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "city": case["city"],
                    "diet": case["diet"],
                    "turns_count": len(case.get("turns", [])),
                    "passed": passed,
                    "constraint_violated": constraint_violated,
                    "elapsed_ms": elapsed_ms,
                    "grounded": grounded_all,
                    "tools_used": tools_used,
                    "cards_count": cards_count,
                    "input_tokens": current_usage["input_tokens"],
                    "output_tokens": current_usage["output_tokens"],
                    "cache_read_tokens": current_usage["cache_read_tokens"],
                    "llm_requests": current_usage["requests"],
                    "cost_usd": round(cost_usd, 6),
                    "failures": failures,
                    "reply_preview": last_reply[:200],
                }
            )

            passed_total = sum(1 for r in results if r["passed"])
            violations_total = sum(1 for r in results if r.get("constraint_violated"))
            tot_in = sum(r["input_tokens"] for r in results)
            tot_out = sum(r["output_tokens"] for r in results)
            tot_cache = sum(r["cache_read_tokens"] for r in results)
            tot_reqs = sum(r["llm_requests"] for r in results)
            tot_cost = _calc_cost_usd(cfg.llm_model, tot_in, tot_out, tot_cache)
            lat_s = [r["elapsed_ms"] / 1000.0 for r in results]

            report = {
                "generated_at": datetime.now(UTC).isoformat(),
                "run_id": run_id,
                "provider": cfg.llm_provider,
                "model": cfg.llm_model,
                "throttle_seconds": throttle_seconds,
                "total_planned": len(target_cases),
                "completed": len(results),
                "passed": passed_total,
                "failed": len(results) - passed_total,
                "constraint_violations": violations_total,
                "rate_pct": round((passed_total / len(results)) * 100, 2),
                "avg_tool_calls": round(sum(len(r["tools_used"]) for r in results) / len(results), 2),
                "avg_latency_ms": round(sum(r["elapsed_ms"] for r in results) / len(results), 1),
                "p50_latency_s": _percentile(lat_s, 50),
                "p95_latency_s": _percentile(lat_s, 95),
                "tokens_and_cost": {
                    "total_input_tokens": tot_in,
                    "total_output_tokens": tot_out,
                    "total_cache_read_tokens": tot_cache,
                    "total_llm_requests": tot_reqs,
                    "avg_input_tokens_per_scenario": round(tot_in / len(results), 1),
                    "avg_output_tokens_per_scenario": round(tot_out / len(results), 1),
                    "total_cost_usd": round(tot_cost, 6),
                    "total_cost_inr": round(tot_cost * USD_TO_INR, 2),
                    "projected_1000_cost_usd": round((tot_cost / len(results)) * 1000, 3),
                    "projected_1000_cost_inr": round((tot_cost / len(results)) * 1000 * USD_TO_INR, 2),
                },
                "results": results,
            }
            REPORT_JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(
                f"[{len(results):2d}/{len(target_cases)}] {case['id']:8s} ({case['category']:16s}) "
                f"{'PASS' if passed else 'FAIL'} {elapsed_ms/1000:5.2f}s "
                f"tok={current_usage['input_tokens']}+{current_usage['output_tokens']} "
                f"reqs={current_usage['requests']} cost=${cost_usd:.5f} tools={tools_used}"
                + (f" fails={failures}" if failures else ""),
                flush=True,
            )

            if idx < len(target_cases) and throttle_seconds > 0:
                await asyncio.sleep(throttle_seconds)
    finally:
        genie_agent_module.genie_agent.run = orig_run  # type: ignore[assignment]

    tracer.flush()
    final_report = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
    _write_markdown_report(final_report)
    t = final_report["tokens_and_cost"]
    print(
        f"\nDONE: {final_report['passed']}/{final_report['completed']} passed "
        f"({final_report['rate_pct']}%) | avg={round(final_report['avg_latency_ms']/1000, 2)}s "
        f"| tokens={t['total_input_tokens']:,}+{t['total_output_tokens']:,} "
        f"| cost=${t['total_cost_usd']:.5f} (Rs.{t['total_cost_inr']:.2f}) "
        f"| report={REPORT_MD_PATH}",
        flush=True,
    )
    return final_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--throttle-seconds", type=float, default=3.0)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--report-name", type=str, default="gemini_30")
    parser.add_argument("--target-count", type=int, default=30)
    args = parser.parse_args()
    REPORT_JSON_PATH = PROJECT_ROOT / "evals" / "reports" / f"{args.report_name}_report.json"
    REPORT_MD_PATH = PROJECT_ROOT / f"EVAL_{args.report_name.upper()}_REPORT.md"
    asyncio.run(
        run_benchmark(
            throttle_seconds=args.throttle_seconds,
            resume=args.resume,
            target_count=args.target_count,
        )
    )
