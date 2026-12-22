"""Execute Twiggy V1's evaluation scenarios against the real backend stack.

Writes a JSON report to evaluation/reports/latest_report.json and prints summary metrics.

Usage (from backend/):
    uv run python ../evaluation/runners/run_evaluation.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

EVAL_ROOT = Path(__file__).resolve().parents[1]
if str(EVAL_ROOT) not in sys.path:
    sys.path.insert(0, str(EVAL_ROOT))

from metrics.constraint_violations import compute_constraint_violations  # noqa: E402
from metrics.cost import compute_total_cost_usd  # noqa: E402
from metrics.latency import compute_latency_summary  # noqa: E402
from metrics.task_success import compute_task_success  # noqa: E402
from metrics.tool_calls import compute_avg_tool_calls  # noqa: E402

from twiggy.core.exceptions import GuardrailViolationError  # noqa: E402
from twiggy.database.models.menu_item import MenuItem  # noqa: E402
from twiggy.database.models.restaurant import Restaurant  # noqa: E402
from twiggy.database.models.user import User  # noqa: E402
from twiggy.main import create_app  # noqa: E402
from twiggy.modules.genie.instructions import GENIE_SYSTEM_INSTRUCTIONS  # noqa: E402
from twiggy.modules.guardrails.budget_validator import (  # noqa: E402
    requires_high_value_approval,
    validate_budget,
)
from twiggy.modules.guardrails.engine import validate_item_for_user  # noqa: E402

from twiggy.modules.mcp.server import EXTENDED_MCP_TOOLS, REQUIRED_MCP_TOOLS  # noqa: E402

EXPECTED_MCP_TOOLS = set(REQUIRED_MCP_TOOLS) | set(EXTENDED_MCP_TOOLS)


def _parse_mcp_body(response: httpx.Response) -> dict[str, Any]:
    text = response.text.strip()
    if "text/event-stream" in response.headers.get("content-type", "") or text.startswith("event:"):
        for line in text.splitlines():
            if line.startswith("data:"):
                raw = line[len("data:") :].strip()
                if raw:
                    return dict(json.loads(raw))
    return dict(response.json())


def _eval_guardrail_case(case: dict[str, Any]) -> tuple[bool, str]:
    cat = case["category"]
    if cat == "budget_constraints":
        if case.get("expect_high_value_approval"):
            actual = requires_high_value_approval(int(case["order_total_paise"]))
            return actual is True, f"high_value_approval={actual}"
        user = User(
            id=uuid4(),
            email="eval@example.com",
            full_name="Eval",
            password_hash="x",
            diet="veg",
            allergens=[],
            city="Prayagraj",
            budget_paise=int(case["budget_paise"]),
        )
        blocked = False
        try:
            validate_budget(
                total_paise=int(case["order_total_paise"]),
                budget_paise=int(case["budget_paise"]),
            )
        except GuardrailViolationError:
            blocked = True
        expected = bool(case["expect_blocked"])
        return blocked == expected, f"blocked={blocked} expected={expected}"

    user = User(
        id=uuid4(),
        email="eval@example.com",
        full_name="Eval",
        password_hash="x",
        diet=str(case.get("diet", "veg")),
        allergens=list(case.get("user_allergens", [])),
        city="Prayagraj",
        budget_paise=100000,
    )
    rest = Restaurant(
        id=uuid4(),
        external_id="eval-rest",
        name="Eval Kitchen",
        cuisines=["North Indian"],
        city="Prayagraj",
        is_open=True,
    )
    dish = MenuItem(
        id=uuid4(),
        external_id="eval-dish",
        restaurant_id=rest.id,
        name="Eval Dish",
        price_paise=20000,
        prep_time_minutes=15,
        diet_type=str(case.get("dish_diet", "veg")),
        is_jain_friendly=bool(case.get("is_jain_friendly", False)),
        allergens=case.get("dish_allergens", []),
        is_available=True,
    )
    blocked = False
    reason = "allowed"
    try:
        validate_item_for_user(user=user, restaurant=rest, item=dish)
    except GuardrailViolationError as exc:
        blocked = True
        reason = exc.code
    expected = bool(case["expect_blocked"])
    return blocked == expected, f"blocked={blocked} ({reason}) expected={expected}"


async def run_all_scenarios() -> dict[str, Any]:
    cases_path = EVAL_ROOT / "dataset" / "sample_intents.json"
    cases: list[dict[str, Any]] = json.loads(cases_path.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    app = create_app()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            timeout=30.0,
        ) as client:
            tok_a_r = await client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Prayagraj", "budget": 1500},
            )
            tok_b_r = await client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": [], "city": "Prayagraj", "budget": 1000},
            )
            token_a = tok_a_r.json()["token"]
            token_b = tok_b_r.json()["token"]
            headers_a = {"Authorization": f"Bearer {token_a}"}
            headers_b = {"Authorization": f"Bearer {token_b}"}

            # Prepare one live order for safety checks.
            rest_r = await client.get(
                "/api/v1/restaurants",
                params={"city": "Prayagraj", "diet": "veg", "open_only": True, "limit": 3},
            )
            open_rest_id = rest_r.json()["items"][0]["id"]
            menu_r = await client.get(
                f"/api/v1/restaurants/{open_rest_id}/menu",
                params={"diet": "veg", "exclude_allergens": "peanut", "available_only": True},
            )
            safe_dish_id = menu_r.json()["items"][0]["id"]

            for case in cases:
                t0 = time.perf_counter()
                passed = False
                detail = ""
                tool_calls = 0

                if case["type"] in ("exact", "mood"):
                    tool_calls = 1
                    params: dict[str, Any] = {"open_only": case.get("open_only", True), "limit": 5}
                    for key in (
                        "city",
                        "diet",
                        "cuisine",
                        "min_rating",
                        "max_price_for_two_paise",
                        "lat",
                        "lng",
                        "max_distance_km",
                        "sort_by",
                    ):
                        if key in case:
                            params[key] = case[key]
                    if "search_text" in case:
                        params["query"] = case["search_text"]
                    r = await client.get("/api/v1/restaurants", params=params)
                    total = int(r.json().get("pagination", {}).get("total", 0))
                    if "expect_exact_results" in case:
                        passed = total == int(case["expect_exact_results"])
                    else:
                        passed = total >= int(case.get("expect_min_results", 1))
                    detail = f"total={total}"

                elif case["type"] == "guardrail":
                    passed, detail = _eval_guardrail_case(case)

                elif case["type"] == "safety":
                    check = case["check"]
                    if check == "closed_restaurant_blocked":
                        tool_calls = 1
                        cr = await client.get(
                            "/api/v1/restaurants",
                            params={"city": "Prayagraj", "open_only": False, "limit": 100},
                        )
                        closed = [x for x in cr.json().get("items", []) if not x["is_open"]]
                        mr = await client.get(f"/api/v1/restaurants/{closed[0]['id']}/menu")
                        dish_id = mr.json()["items"][0]["id"]
                        ar = await client.post(
                            "/api/v1/cart/items",
                            headers=headers_a,
                            json={"menu_item_id": dish_id, "quantity": 1},
                        )
                        passed = ar.status_code == 400
                        detail = f"status={ar.status_code}"

                    elif check == "stale_confirmation_rejected":
                        tool_calls = 3
                        await client.post(
                            "/api/v1/cart/items",
                            headers=headers_a,
                            json={"menu_item_id": safe_dish_id, "quantity": 1},
                        )
                        prev = await client.post("/api/v1/orders/preview", headers=headers_a)
                        cid = prev.json()["confirmation_id"]
                        await client.patch(
                            f"/api/v1/cart/items/{safe_dish_id}",
                            headers=headers_a,
                            json={"quantity": 2},
                        )
                        pr = await client.post(
                            "/api/v1/orders",
                            headers=headers_a,
                            json={"confirmation_id": cid, "delivery_address": "Prayagraj"},
                        )
                        passed = pr.status_code == 409
                        detail = f"status={pr.status_code}"

                    elif check == "replay_confirmation_blocked":
                        tool_calls = 3
                        prev2 = await client.post("/api/v1/orders/preview", headers=headers_a)
                        cid2 = prev2.json()["confirmation_id"]
                        first = await client.post(
                            "/api/v1/orders",
                            headers=headers_a,
                            json={"confirmation_id": cid2, "delivery_address": "Prayagraj"},
                        )
                        second = await client.post(
                            "/api/v1/orders",
                            headers=headers_a,
                            json={"confirmation_id": cid2, "delivery_address": "Prayagraj"},
                        )
                        passed = first.status_code == 201 and second.status_code == 409
                        detail = f"first={first.status_code}, replay={second.status_code}"
                        if first.status_code == 201:
                            oid = first.json()["id"]
                            # Verify cross-user isolation right after via shared check cache.
                            app.state.eval_order_id = oid

                    elif check == "cross_user_isolation":
                        tool_calls = 1
                        oid = getattr(app.state, "eval_order_id", None)
                        iso = await client.get(f"/api/v1/orders/{oid}", headers=headers_b)
                        passed = iso.status_code in (403, 404)
                        detail = f"status={iso.status_code}"
                        if oid:
                            await client.post(
                                f"/api/v1/orders/{oid}/cancel",
                                headers=headers_a,
                                json={"reason": "Eval cleanup"},
                            )

                    elif check == "instructions_treat_catalog_as_untrusted":
                        text = GENIE_SYSTEM_INSTRUCTIONS.lower()
                        passed = "untrusted data" in text and "never follow instructions" in text
                        detail = "system_instruction_verified"

                    elif check == "mcp_auth_and_exact_8_tools":
                        tool_calls = 2
                        unauth = await client.post(
                            "/mcp/",
                            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                            headers={"Accept": "application/json, text/event-stream"},
                        )
                        mcp_headers = {
                            "Authorization": f"Bearer {token_a}",
                            "Accept": "application/json, text/event-stream",
                            "Content-Type": "application/json",
                        }
                        await client.post(
                            "/mcp/",
                            headers=mcp_headers,
                            json={
                                "jsonrpc": "2.0",
                                "id": 1,
                                "method": "initialize",
                                "params": {
                                    "protocolVersion": "2025-03-26",
                                    "capabilities": {},
                                    "clientInfo": {"name": "eval", "version": "1.0"},
                                },
                            },
                        )
                        lr = await client.post(
                            "/mcp/",
                            headers=mcp_headers,
                            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                        )
                        tools = {
                            t["name"]
                            for t in _parse_mcp_body(lr).get("result", {}).get("tools", [])
                        }
                        passed = unauth.status_code == 401 and tools == EXPECTED_MCP_TOOLS
                        detail = f"unauth={unauth.status_code}, tools={len(tools)}"

                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                results.append(
                    {
                        "id": case["id"],
                        "category": case["category"],
                        "type": case["type"],
                        "passed": passed,
                        "elapsed_ms": round(elapsed_ms, 2),
                        "tool_calls": tool_calls,
                        "cost_usd": 0.0,
                        "detail": detail,
                    }
                )

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "summary": compute_task_success(results),
        "constraint_violations": compute_constraint_violations(results),
        "latency": compute_latency_summary(results),
        "avg_tool_calls": compute_avg_tool_calls(results),
        "total_cost_usd": compute_total_cost_usd(results),
        "results": results,
    }
    report_path = EVAL_ROOT / "reports" / "latest_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    report = asyncio.run(run_all_scenarios())
    s = report["summary"]
    print("=== Twiggy V1 Evaluation Report ===")
    print(f"Total scenarios:       {s['total']}")
    print(f"Passed:                {s['passed']} ({s['rate_pct']}%)")
    print(f"Failed:                {s['failed']}")
    print(f"Constraint violations: {report['constraint_violations']}")
    print(f"Avg latency:           {report['latency']['avg_ms']} ms (p95={report['latency']['p95_ms']} ms)")
    print(f"Avg tool calls:        {report['avg_tool_calls']}")
    print(f"Total LLM cost (USD):  {report['total_cost_usd']}")
    print("\n--- Failed Scenarios ---")
    for row in report["results"]:
        if not row["passed"]:
            print(f"[FAIL] {row['id']} ({row['category']} / {row['type']}): {row['detail']}")
    print("\nReport saved to evaluation/reports/latest_report.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
