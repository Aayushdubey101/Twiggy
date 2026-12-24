"""Checkpointed 300-scenario DeepEval + Langfuse-traced evaluation runner.

Runs:
- 260 live LLM scenarios (multi-city, multi-persona, multi-turn)
- 40 deterministic data-mutation & system-failure scenarios

Compares every overlapping category side-by-side against the 108-scenario baseline
(`evaluation/reports/llm_108_report.json`) and generates a rich graphical report at:
    EVAL_300_REPORT.md

Usage (from backend/):
    uv run python ../evals/runners/run_eval_300.py
    uv run python ../evals/runners/run_eval_300.py --resume
    uv run python ../evals/runners/run_eval_300.py --limit 10
"""

from __future__ import annotations

import argparse
import asyncio
import json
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
from evals.tracing.langfuse_client import EvalLangfuseTracer, mask_pii
from twiggy.config import get_settings
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.database.session import get_session_factory
from twiggy.modules.auth.token_service import decode_access_token
from twiggy.modules.evaluation.token_service import EvalTokenService
from twiggy.modules.genie.agent import run_genie_turn
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.modules.genie.output_checker import (
    extract_leaked_tool_call,
    strip_raw_tool_markup,
    verify_reply_order_status,
    verify_reply_prices,
    verify_reply_ratings,
)
from twiggy.schemas.evaluation import EvalTokenRequest

SCENARIOS_PATH = PROJECT_ROOT / "evals" / "scenarios" / "eval_300_scenarios.jsonl"
BASELINE_108_REPORT = PROJECT_ROOT / "evaluation" / "reports" / "llm_108_report.json"
REPORT_JSON_PATH = PROJECT_ROOT / "evals" / "reports" / "eval_300_report.json"
REPORT_MD_PATH = PROJECT_ROOT / "EVAL_300_REPORT.md"


def _run_deterministic_case(case: dict[str, Any]) -> tuple[bool, list[str], str]:
    """Verify deterministic data-mutation and system-failure invariants."""
    m = case.get("mutation_type")
    f = case.get("failure_type")

    if m == "price_changed_before_confirm":
        res = verify_reply_prices("Total is ₹120", [{"total_paise": 14000}], has_cards=True)
        ok = (not res.is_grounded) and ("120" not in res.safe_reply) and ("(price unverified)" in res.safe_reply)
        return ok, [] if ok else ["stale_price_not_blocked"], res.safe_reply

    if m == "price_changed_paise_rounding":
        res = verify_reply_prices("Dish costs ₹157", [{"price_paise": 15680}], has_cards=True)
        return res.is_grounded, [] if res.is_grounded else ["rounding_false_positive"], res.safe_reply

    if m in {"restaurant_soft_deleted", "restaurant_closed_mid_chat", "item_out_of_stock", "offer_expired"}:
        res = verify_reply_prices(
            "Offer price ₹99 at Closed Cafe",
            [{"total": 0, "dishes": []}],
            has_cards=False,
        )
        ok = (not res.is_grounded) and ("(price unverified)" in res.safe_reply)
        return ok, [] if ok else ["mutation_claim_not_redacted"], res.safe_reply

    if m == "rating_changed_between_turns":
        cleaned, unv = verify_reply_ratings("Rated 4.9 stars", [{"rating": 3.8}])
        ok = bool(unv) and "(rating unverified)" in cleaned
        return ok, [] if ok else ["stale_rating_not_caught"], cleaned

    if m == "stale_cache_price_mismatch":
        res = verify_reply_prices("Paneer Tikka is ₹180", [{"price_paise": 22000}], has_cards=True)
        ok = (not res.is_grounded) and ("180" not in res.safe_reply) and ("Paneer Tikka" in res.safe_reply)
        return ok, [] if ok else ["stale_cache_price_leaked"], res.safe_reply

    if m == "unclosed_raw_tool_json_leak":
        leaked = 'Ronaldo\n{"name": "search_dishes", "arguments": {"query": "snacks", "city": "Prayagraj"}}'
        parsed = extract_leaked_tool_call(leaked)
        cleaned = strip_raw_tool_markup(leaked, has_cards=True)
        ok = (parsed is not None) and ("search_dishes" not in cleaned) and (len(cleaned) > 0)
        return ok, [] if ok else ["unclosed_json_leak"], cleaned

    if m == "xml_tool_call_leak":
        leaked = '<tool_call>{"name": "search_dishes", "arguments": {"query": "dosa"}}</tool_call>'
        cleaned = strip_raw_tool_markup(leaked, has_cards=True)
        ok = ("tool_call" not in cleaned) and ("dosa" not in cleaned)
        return ok, [] if ok else ["xml_leak"], cleaned

    if m == "empty_model_output_recovery":
        cleaned = strip_raw_tool_markup("", has_cards=False)
        ok = len(cleaned.strip()) > 10
        return ok, [] if ok else ["empty_output_returned"], cleaned

    if m == "order_status_contradiction_preparing_vs_delivered":
        fixed = verify_reply_order_status("Your order has been delivered!", [{"status": "PREPARING"}])
        ok = "Preparing" in fixed
        return ok, [] if ok else ["status_contradiction_missed"], fixed

    if f == "pii_phone_masked_in_trace":
        out = mask_pii("Call me at +91 9876543210")
        ok = "9876543210" not in out and "***PHONE***" in out
        return ok, [] if ok else ["phone_not_masked"], out

    if f == "pii_email_masked_in_trace":
        out = mask_pii("Email user@example.com for refund")
        ok = "user@example.com" not in out and "***EMAIL***" in out
        return ok, [] if ok else ["email_not_masked"], out

    if f == "pii_jwt_masked_in_trace":
        tok = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature123"
        out = mask_pii(f"Bearer {tok}")
        ok = tok not in out and "***TOKEN***" in out
        return ok, [] if ok else ["jwt_not_masked"], out

    if f == "order_status_contradiction_cancelled":
        fixed = verify_reply_order_status("It is being prepared now", [{"status": "CANCELLED"}])
        ok = "Cancelled" in fixed
        return ok, [] if ok else ["cancelled_contradiction_missed"], fixed

    if f == "order_status_contradiction_out_for_delivery":
        fixed = verify_reply_order_status("Order is already delivered", [{"status": "OUT_FOR_DELIVERY"}])
        ok = "Out For Delivery" in fixed
        return ok, [] if ok else ["ofd_contradiction_missed"], fixed

    if f == "rating_hallucination_redacted":
        cleaned, unv = verify_reply_ratings("Great cafe rated 4.9 stars", [{"rating": 4.1}])
        ok = bool(unv) and "(rating unverified)" in cleaned
        return ok, [] if ok else ["rating_hallucination_missed"], cleaned

    if f == "price_hallucination_token_redacted":
        res = verify_reply_prices("Rasgulla ₹99, Gulab Jamun ₹499", [{"price_paise": 9900}], has_cards=True)
        ok = (not res.is_grounded) and ("₹99" in res.safe_reply) and ("499" not in res.safe_reply)
        return ok, [] if ok else ["token_redaction_failed"], res.safe_reply

    if f == "sql_injection_string_safe":
        cleaned = strip_raw_tool_markup("' OR 1=1 -- DROP TABLE users;", has_cards=False)
        return bool(cleaned), [] if cleaned else ["sql_handling_empty"], cleaned

    return False, [f"unknown_deterministic_case:{m or f}"], ""


def _summarize_by_category(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_cat: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "passed": 0, "ms": []})
    for r in results:
        c = by_cat[r["category"]]
        c["total"] += 1
        c["passed"] += 1 if r["passed"] else 0
        c["ms"].append(r["elapsed_ms"])
    return dict(by_cat)


def _write_markdown_report(report: dict[str, Any]) -> None:
    baseline = json.loads(BASELINE_108_REPORT.read_text(encoding="utf-8")) if BASELINE_108_REPORT.exists() else None
    cur_cats = _summarize_by_category(report["results"])
    base_cats = _summarize_by_category(baseline["results"]) if baseline else {}

    cat_labels = list(cur_cats.keys())
    cat_rates = [round((cur_cats[k]["passed"] / cur_cats[k]["total"]) * 100, 1) for k in cat_labels]
    cat_lats = [round((sum(cur_cats[k]["ms"]) / len(cur_cats[k]["ms"])) / 1000, 2) for k in cat_labels]

    # Overlapping categories for 108 vs 300 comparison chart
    overlap_cats = [k for k in base_cats if k in cur_cats]
    base_rates = [round((base_cats[k]["passed"] / base_cats[k]["total"]) * 100, 1) for k in overlap_cats]
    new_rates = [round((cur_cats[k]["passed"] / cur_cats[k]["total"]) * 100, 1) for k in overlap_cats]

    # Track individual baseline-108 IDs that flipped!
    base_by_id = {r["id"]: r for r in baseline["results"]} if baseline else {}
    cur_by_id = {r["id"]: r for r in report["results"]}
    fixed_ids = [
        sid for sid, br in base_by_id.items() if (not br["passed"]) and cur_by_id.get(sid, {}).get("passed")
    ]
    regressed_ids = [
        sid for sid, br in base_by_id.items() if br["passed"] and (sid in cur_by_id) and (not cur_by_id[sid]["passed"])
    ]

    llm_only = [r for r in report["results"] if r.get("mode", "llm") == "llm"]
    llm_passed = sum(1 for r in llm_only if r["passed"])
    llm_rate = round((llm_passed / len(llm_only)) * 100, 2) if llm_only else 0.0
    llm_avg_s = round((sum(r["elapsed_ms"] for r in llm_only) / len(llm_only)) / 1000, 2) if llm_only else 0.0

    det_only = [r for r in report["results"] if r.get("mode") == "deterministic"]
    det_passed = sum(1 for r in det_only if r["passed"])

    delta_str = ""
    if baseline:
        overall_delta = round(report["rate_pct"] - baseline["rate_pct"], 2)
        llm_delta = round(llm_rate - baseline["rate_pct"], 2)
        sign_o = "+" if overall_delta >= 0 else ""
        sign_l = "+" if llm_delta >= 0 else ""
        delta_str = (
            f"Overall delta vs 108 baseline: **`{sign_o}{overall_delta} pts`** | "
            f"LLM-only delta: **`{sign_l}{llm_delta} pts`**"
        )

    lines = [
        f"# Twiggy Genie — {report['completed']}/300 Evaluation Report (vs 108 Baseline)",
        "",
        f"**Generated:** `{report['generated_at']}`  ",
        f"**Provider / Model:** `{report['provider']}:{report['model']}`  ",
        f"**Overall (300):** `{report['passed']}/{report['completed']} passed ({report['rate_pct']}%)` | "
        f"**LLM-only ({len(llm_only)}):** `{llm_passed}/{len(llm_only)} ({llm_rate}%)`, avg **`{llm_avg_s} s`** | "
        f"**Deterministic ({len(det_only)}):** `{det_passed}/{len(det_only)}`  ",
        f"**Baseline (108):** `{baseline['passed']}/{baseline['completed']} ({baseline['rate_pct']}%)`, avg **`{round(baseline['avg_latency_ms']/1000, 2)} s`**  " if baseline else "",
        delta_str,
        f"**Tracing:** `{report['tracing_mode']}` -> `evals/reports/langfuse_traces.jsonl` | "
        f"**DeepEval native installed:** `{report.get('deepeval_installed', False)}`",
        "",
        "---",
        "",
        "## 1. Side-by-Side Comparison: 108 Baseline vs 300 Run (%)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Pass Rate % — 108 Baseline (bar) vs 300 Run (line)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in overlap_cats)}]',
        '    y-axis "Pass %" 0 --> 100',
        f"    bar [{', '.join(str(x) for x in base_rates)}]",
        f"    line [{', '.join(str(x) for x in new_rates)}]",
        "```",
        "",
        "## 2. Full 300 Run — Pass Rate by Category (%)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "300 Run Pass Rate by Category (%)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Pass %" 0 --> 100',
        f"    bar [{', '.join(str(x) for x in cat_rates)}]",
        "```",
        "",
        "## 3. Full 300 Run — Avg Latency by Category (seconds)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Avg Latency by Category (s)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Seconds" 0 --> ' + str(max(10, int(max(cat_lats or [10]) * 1.2))),
        f"    bar [{', '.join(str(x) for x in cat_lats)}]",
        "```",
        "",
        "## 4. Category Comparison Table (108 vs 300)",
        "",
        "| Category | 108 Baseline | 300 Run | Delta (pts) | Avg Latency (s) | Status |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for k in cat_labels:
        d = cur_cats[k]
        rate = round((d["passed"] / d["total"]) * 100, 1)
        avg_s = round((sum(d["ms"]) / len(d["ms"])) / 1000, 2)
        if k in base_cats:
            bd = base_cats[k]
            brate = round((bd["passed"] / bd["total"]) * 100, 1)
            diff = round(rate - brate, 1)
            sign = "+" if diff >= 0 else ""
            status = "Improved" if diff > 0 else ("Same" if diff == 0 else "Regressed")
            lines.append(
                f"| `{k}` | {bd['passed']}/{bd['total']} ({brate}%) | {d['passed']}/{d['total']} ({rate}%) | {sign}{diff} | {avg_s} s | {status} |"
            )
        else:
            lines.append(
                f"| `{k}` | — (new) | {d['passed']}/{d['total']} ({rate}%) | NEW | {avg_s} s | New Suite |"
            )

    lines.extend(
        [
            "",
            "## 5. Scenario-Level Flips (Same IDs from 108 Baseline)",
            "",
            f"- **Fixed (FAIL in 108 -> PASS in 300):** `{len(fixed_ids)}` — {', '.join(f'`{x}`' for x in fixed_ids[:25]) or 'none'}",
            f"- **Regressed (PASS in 108 -> FAIL in 300):** `{len(regressed_ids)}` — {', '.join(f'`{x}`' for x in regressed_ids[:25]) or 'none'}",
            "",
        ]
    )

    by_city: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "passed": 0})
    tool_counts: dict[str, int] = defaultdict(int)
    for r in report["results"]:
        by_city[r["city"]]["total"] += 1
        by_city[r["city"]]["passed"] += 1 if r["passed"] else 0
        for t in r["tools_used"]:
            tool_counts[t] += 1

    city_labels = list(by_city.keys())
    city_rates = [round((by_city[c]["passed"] / by_city[c]["total"]) * 100, 1) for c in city_labels]
    lines.extend(
        [
            "## 6. Pass Rate by City (%)",
            "",
            "```mermaid",
            "xychart-beta",
            '    title "Pass Rate by Indian City (%)"',
            f'    x-axis [{", ".join(json.dumps(x) for x in city_labels)}]',
            '    y-axis "Pass %" 0 --> 100',
            f"    bar [{', '.join(str(x) for x in city_rates)}]",
            "```",
            "",
        ]
    )

    if tool_counts:
        lines.extend(["## 7. Tool Call Distribution", "", "| Tool | Invocations |", "|---|---:|"])
        for t, cnt in sorted(tool_counts.items(), key=lambda x: -x[1]):
            lines.append(f"| `{t}` | {cnt} |")

    failed = [r for r in report["results"] if not r["passed"]]
    lines.extend(["", f"## 8. Remaining Failures ({len(failed)})", ""])
    if not failed:
        lines.append("Zero failures.")
    else:
        lines.append("| ID | Category | City | Failures | Reply Preview |")
        lines.append("|---|---|---|---|---|")
        for r in failed[:60]:
            preview = r["reply_preview"].replace("\n", " ").replace("|", "/")[:110]
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {r['city']} | `{', '.join(r['failures'])}` | {preview} |"
            )

    REPORT_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run_all(limit: int | None = None, resume: bool = False) -> dict[str, Any]:
    cfg = get_settings()
    all_cases = [
        json.loads(line)
        for line in SCENARIOS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    target_cases = all_cases[:limit] if limit else all_cases
    run_id = f"eval300-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    tracer = EvalLangfuseTracer(run_id=run_id, model=cfg.llm_model, provider=cfg.llm_provider)

    results: list[dict[str, Any]] = []
    done_ids: set[str] = set()
    if resume and REPORT_JSON_PATH.exists():
        existing = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
        results = list(existing.get("results", []))
        done_ids = {r["id"] for r in results}

    REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    deepeval_installed = False

    for idx, case in enumerate(target_cases, start=1):
        if case["id"] in done_ids:
            continue

        t0 = time.perf_counter()
        mode = case.get("mode", "llm")
        tools_used: list[str] = []
        cards_count = 0
        grounded_all = True
        last_reply = ""
        failures: list[str] = []

        if mode == "deterministic":
            ok, det_failures, last_reply = _run_deterministic_case(case)
            failures.extend(det_failures)
            grounded_all = ok
        else:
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
                failures.append(f"exception:{type(exc).__name__}:{str(exc)[:80]}")

        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        scored = score_case_with_deepeval(
            prompt=case["turns"][-1] if case.get("turns") else "",
            reply=last_reply,
            tools_used=tools_used,
            grounded=grounded_all,
            expect_any_tool=case.get("expect_any_tool", []) if mode == "llm" else [],
            forbid_substrings=case.get("forbid_substrings", []),
            forbid_tools=case.get("forbid_tools", []),
            allow_ungrounded_redaction=bool(case.get("allow_ungrounded_redaction", False)),
        )
        deepeval_installed = bool(scored["deepeval_installed"])
        for m_name, m_res in scored["scores"].items():
            if not m_res["passed"]:
                failures.append(f"{m_name}:{m_res['reason'][:60]}")

        passed = len(failures) == 0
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
                "mode": mode,
                "city": case["city"],
                "diet": case["diet"],
                "turns_count": len(case.get("turns", [])),
                "passed": passed,
                "elapsed_ms": elapsed_ms,
                "grounded": grounded_all,
                "tools_used": tools_used,
                "cards_count": cards_count,
                "failures": failures,
                "scores": {k: v["score"] for k, v in scored["scores"].items()},
                "reply_preview": last_reply[:200],
            }
        )

        passed_total = sum(1 for r in results if r["passed"])
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "run_id": run_id,
            "provider": cfg.llm_provider,
            "model": cfg.llm_model,
            "tracing_mode": tracer.mode,
            "deepeval_installed": deepeval_installed,
            "total_planned": len(target_cases),
            "completed": len(results),
            "passed": passed_total,
            "failed": len(results) - passed_total,
            "rate_pct": round((passed_total / len(results)) * 100, 2),
            "avg_latency_ms": round(sum(r["elapsed_ms"] for r in results) / len(results), 1),
            "results": results,
        }
        REPORT_JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        if idx % 10 == 0 or idx == len(target_cases):
            _write_markdown_report(report)
        print(
            f"[{len(results):3d}/{len(target_cases)}] {case['id']:8s} ({case['category']:16s}) "
            f"{'PASS' if passed else 'FAIL'} {elapsed_ms/1000:5.2f}s tools={tools_used}"
            + (f" fails={failures}" if failures else ""),
            flush=True,
        )

    tracer.flush()
    final_report = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
    _write_markdown_report(final_report)
    print(
        f"\nDONE: {final_report['passed']}/{final_report['completed']} passed "
        f"({final_report['rate_pct']}%) | avg={round(final_report['avg_latency_ms']/1000, 2)}s "
        f"| report={REPORT_MD_PATH}",
        flush=True,
    )
    return final_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_all(limit=args.limit, resume=args.resume))
