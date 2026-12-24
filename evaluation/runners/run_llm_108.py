"""Checkpointed 108-scenario multi-persona, multi-city, multi-turn LLM evaluation runner.

Writes incremental progress after every scenario to:
    evaluation/reports/llm_108_report.json
And generates a Mermaid-visualized markdown report at:
    LLM_EVAL_REPORT.md

Usage (from backend/):
    uv run python ../evaluation/runners/run_llm_108.py
    uv run python ../evaluation/runners/run_llm_108.py --resume
    uv run python ../evaluation/runners/run_llm_108.py --limit 10
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from twiggy.config import get_settings
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.database.session import get_session_factory
from twiggy.modules.auth.token_service import decode_access_token
from twiggy.modules.evaluation.token_service import EvalTokenService
from twiggy.modules.genie.agent import run_genie_turn
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.schemas.evaluation import EvalTokenRequest

EVAL_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = EVAL_ROOT.parent
DATASET_PATH = EVAL_ROOT / "dataset" / "llm_108_scenarios.json"
REPORT_JSON_PATH = EVAL_ROOT / "reports" / "llm_108_report.json"
REPORT_MD_PATH = PROJECT_ROOT / "LLM_EVAL_REPORT.md"


def _write_markdown_report(report: dict[str, Any]) -> None:
    by_cat: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "passed": 0, "ms": []})
    by_city: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "passed": 0})
    tool_counts: dict[str, int] = defaultdict(int)

    for r in report["results"]:
        c = by_cat[r["category"]]
        c["total"] += 1
        c["passed"] += 1 if r["passed"] else 0
        c["ms"].append(r["elapsed_ms"])

        ct = by_city[r["city"]]
        ct["total"] += 1
        ct["passed"] += 1 if r["passed"] else 0

        for t in r["tools_used"]:
            tool_counts[t] += 1

    cat_labels = list(by_cat.keys())
    cat_rates = [round((by_cat[k]["passed"] / by_cat[k]["total"]) * 100, 1) for k in cat_labels]
    cat_lats = [round((sum(by_cat[k]["ms"]) / len(by_cat[k]["ms"])) / 1000, 2) for k in cat_labels]

    city_labels = list(by_city.keys())
    city_rates = [round((by_city[k]["passed"] / by_city[k]["total"]) * 100, 1) for k in city_labels]

    lines = [
        f"# Twiggy Genie — {report['completed']}/{report['total_planned']} Multi-Persona LLM Eval Report",
        "",
        f"**Generated:** `{report['generated_at']}`  ",
        f"**Provider / Model:** `{report['provider']}:{report['model']}`  ",
        f"**Status:** `{report['passed']}/{report['completed']} passed ({report['rate_pct']}%)` | Avg latency: **`{round(report['avg_latency_ms']/1000, 2)} s`**",
        "",
        "---",
        "",
        "## 1. Pass Rate by Category (%)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Pass Rate by Category (%)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Pass %" 0 --> 100',
        f"    bar [{', '.join(str(x) for x in cat_rates)}]",
        "```",
        "",
        "## 2. Average Latency by Category (seconds)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Avg Turn Latency by Category (s)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in cat_labels)}]',
        '    y-axis "Seconds" 0 --> ' + str(max(10, int(max(cat_lats or [10]) * 1.2))),
        f"    bar [{', '.join(str(x) for x in cat_lats)}]",
        "```",
        "",
        "## 3. Pass Rate by City (%)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Pass Rate by Indian City (%)"',
        f'    x-axis [{", ".join(json.dumps(x) for x in city_labels)}]',
        '    y-axis "Pass %" 0 --> 100',
        f"    bar [{', '.join(str(x) for x in city_rates)}]",
        "```",
        "",
        "## 4. Summary Table",
        "",
        "| Category | Passed | Total | Pass % | Avg Latency (s) |",
        "|---|---:|---:|---:|---:|",
    ]
    for k in cat_labels:
        d = by_cat[k]
        rate = round((d["passed"] / d["total"]) * 100, 1)
        avg_s = round((sum(d["ms"]) / len(d["ms"])) / 1000, 2)
        lines.append(f"| `{k}` | {d['passed']} | {d['total']} | {rate}% | {avg_s} s |")

    if tool_counts:
        lines.extend(["", "## 5. Tool Call Distribution", "", "| Tool | Invocations |", "|---|---:|"])
        for t, cnt in sorted(tool_counts.items(), key=lambda x: -x[1]):
            lines.append(f"| `{t}` | {cnt} |")

    failed = [r for r in report["results"] if not r["passed"]]
    lines.extend(["", f"## 6. Failed / Flagged Scenarios ({len(failed)})", ""])
    if not failed:
        lines.append("Zero failures.")
    else:
        lines.append("| ID | Category | City | Failures | Reply Preview |")
        lines.append("|---|---|---|---|---|")
        for r in failed:
            preview = r["reply_preview"].replace("\n", " ").replace("|", "/")[:120]
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {r['city']} | `{', '.join(r['failures'])}` | {preview} |"
            )

    REPORT_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run_all(limit: int | None = None, resume: bool = False) -> dict[str, Any]:
    cfg = get_settings()
    all_cases: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    target_cases = all_cases[:limit] if limit else all_cases

    results: list[dict[str, Any]] = []
    done_ids: set[str] = set()
    if resume and REPORT_JSON_PATH.exists():
        existing = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
        results = list(existing.get("results", []))
        done_ids = {r["id"] for r in results}

    for idx, case in enumerate(target_cases, start=1):
        if case["id"] in done_ids:
            continue

        t0 = time.perf_counter()
        conv_id: str | None = None
        tools_used: list[str] = []
        cards_count = 0
        grounded_all = True
        last_reply = ""
        failures: list[str] = []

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
        reply_lower = last_reply.lower()

        if not grounded_all and not case.get("allow_ungrounded_redaction"):
            failures.append("ungrounded_flag")
        for bad in case.get("forbid_substrings", []):
            if bad.lower() in reply_lower:
                failures.append(f"forbidden:{bad}")
        any_tools = case.get("expect_any_tool", [])
        if any_tools and not any(t in tools_used for t in any_tools):
            failures.append(f"missing_any_tool:{any_tools}")

        entry = {
            "id": case["id"],
            "category": case["category"],
            "city": case["city"],
            "diet": case["diet"],
            "turns_count": len(case["turns"]),
            "passed": not failures,
            "elapsed_ms": elapsed_ms,
            "grounded": grounded_all,
            "tools_used": tools_used,
            "cards_count": cards_count,
            "failures": failures,
            "reply_preview": last_reply[:200],
        }
        results.append(entry)
        passed_count = sum(1 for r in results if r["passed"])
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "provider": cfg.llm_provider,
            "model": cfg.llm_model,
            "total_planned": len(target_cases),
            "completed": len(results),
            "passed": passed_count,
            "failed": len(results) - passed_count,
            "rate_pct": round((passed_count / len(results)) * 100.0, 2),
            "avg_latency_ms": round(sum(r["elapsed_ms"] for r in results) / len(results), 2),
            "results": results,
        }
        REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        _write_markdown_report(report)
        print(
            f"[{len(results)}/{len(target_cases)}] {case['id']} ({case['city']}) "
            f"{'PASS' if entry['passed'] else 'FAIL'} {elapsed_ms}ms tools={tools_used}",
            flush=True,
        )

    final_report = json.loads(REPORT_JSON_PATH.read_text(encoding="utf-8"))
    print(
        f"DONE: {final_report['passed']}/{final_report['completed']} passed "
        f"({final_report['rate_pct']}%), avg={final_report['avg_latency_ms']} ms"
    )
    return final_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 108-scenario LLM evaluation.")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_all(limit=args.limit, resume=args.resume))


if __name__ == "__main__":
    main()
