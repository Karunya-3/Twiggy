"""End-to-end reproducible evaluation runner for Twiggy Genie.

Run from backend/:
    python -m evals.run_evaluations --limit 25
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from agent.agent import GenieAgent
from agent.conversation_manager import ConversationManager
from agent.gemini_client import GeminiClient
from agent.tool_executor import MCPToolExecutor
from app.api.deps import get_db
from app.core.config import get_settings
from app.database.collections import DISHES_COLLECTION, RESTAURANTS_COLLECTION
from app.database.connection import close_mongo_connection, connect_to_mongo
from app.main import create_app
from evals.load_intents import DEFAULT_INTENTS_PATH, load_intents
from evals.metrics import aggregate_metrics, evaluate_scenario
from evals.report import write_reports
from mcp_server.backend_client import BackendClient, set_backend_client
from mcp_server.server import create_mcp_app

RESULTS_DIR = Path(__file__).resolve().parent / "results"


async def run_evaluations(
    *,
    limit: int = 25,
    delay_seconds: float = 1.0,
) -> dict[str, Any]:
    settings = get_settings()
    settings.RATE_LIMIT_REQUESTS = 10000
    scenarios = load_intents(DEFAULT_INTENTS_PATH, limit=limit)

    db = await connect_to_mongo()
    try:
        rest_docs = await db[RESTAURANTS_COLLECTION].find({}).to_list(length=500)
        dish_docs = await db[DISHES_COLLECTION].find({}).to_list(length=5000)
        restaurants_lookup = {r["id"]: r for r in rest_docs}
        dishes_lookup = {d["id"]: d for d in dish_docs}

        commerce_app = create_app()
        commerce_app.dependency_overrides[get_db] = lambda: db

        set_backend_client(
            BackendClient(
                base_url="http://127.0.0.1:8000",
                transport=httpx.ASGITransport(app=commerce_app),
            )
        )
        mcp_app = create_mcp_app()

        def mcp_http_factory(token: str) -> httpx.AsyncClient:
            return httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app),
                base_url="http://127.0.0.1:8001",
                headers={"Authorization": f"Bearer {token}"},
                timeout=30.0,
            )

        gemini_client = GeminiClient()
        conv_mgr = ConversationManager(db)
        tool_executor = MCPToolExecutor(
            mcp_url="http://127.0.0.1:8001/mcp",
            http_client_factory=mcp_http_factory,
        )
        agent = GenieAgent(
            gemini_client=gemini_client,
            conversation_manager=conv_mgr,
            tool_executor=tool_executor,
        )

        scenario_results: list[dict[str, Any]] = []
        async with mcp_app.router.lifespan_context(mcp_app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=commerce_app),
                base_url="http://127.0.0.1:8000",
                timeout=20.0,
            ) as api_client:
                for idx, sc in enumerate(scenarios):
                    # 1. Create fresh isolated evaluation user via POST /api/eval/token
                    token_resp = await api_client.post(
                        "/api/eval/token",
                        json={
                            "diet": sc.diet,
                            "allergens": sc.allergens,
                            "city": sc.city,
                            "budget": sc.budget,
                        },
                    )
                    token_resp.raise_for_status()
                    token = token_resp.json()["token"]
                    headers = {"Authorization": f"Bearer {token}"}

                    me_resp = await api_client.get("/api/auth/me", headers=headers)
                    me_resp.raise_for_status()
                    user_profile = me_resp.json()

                    # 2. Execute real GenieAgent turn
                    usage_start = len(gemini_client.usage_history)
                    events: list[dict[str, Any]] = []
                    gemini_err: str | None = None
                    t0 = time.perf_counter()
                    try:
                        async for evt in agent.run_turn_stream(
                            user=user_profile,
                            token=token,
                            user_message=sc.text,
                        ):
                            events.append(evt)
                    except Exception as exc:
                        gemini_err = str(exc)
                    latency_ms = (time.perf_counter() - t0) * 1000.0

                    # Slice token usage recorded during this scenario
                    turn_usages = gemini_client.usage_history[usage_start:]
                    token_usage = {
                        "prompt_tokens": sum(u["prompt_tokens"] for u in turn_usages),
                        "output_tokens": sum(u["output_tokens"] for u in turn_usages),
                        "total_tokens": sum(u["total_tokens"] for u in turn_usages),
                    }

                    # 3. Inspect backend cart state
                    cart_resp = await api_client.get("/api/cart", headers=headers)
                    cart_after = cart_resp.json() if cart_resp.status_code == 200 else {}

                    res = evaluate_scenario(
                        scenario=sc,
                        events=events,
                        cart_after=cart_after,
                        dishes_lookup=dishes_lookup,
                        restaurants_lookup=restaurants_lookup,
                        latency_ms=latency_ms,
                        token_usage=token_usage,
                        gemini_error=gemini_err,
                    )
                    scenario_results.append(res)

                    if delay_seconds > 0 and idx < len(scenarios) - 1:
                        await asyncio.sleep(delay_seconds)
    finally:
        await close_mongo_connection()

    metrics = aggregate_metrics(scenario_results)
    report_data = {
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "gemini_model": settings.GEMINI_MODEL,
            "timeout_seconds": settings.GEMINI_TIMEOUT_SECONDS,
            "max_retries": settings.GEMINI_MAX_RETRIES,
            "dataset_version": "twiggy_genie_v1",
            "backend_version": "0.1.0",
            "limit": limit,
        },
        "metrics": metrics,
        "scenarios": scenario_results,
    }

    write_reports(
        report_data=report_data,
        json_path=RESULTS_DIR / "latest_results.json",
        md_path=RESULTS_DIR / "latest_report.md",
    )
    return report_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie end-to-end evaluations.")
    parser.add_argument("--limit", type=int, default=25, help="Number of intents to run (default: 25)")
    parser.add_argument("--delay-seconds", type=float, default=1.0, help="Delay between scenarios")
    args = parser.parse_args()

    data = asyncio.run(run_evaluations(limit=args.limit, delay_seconds=args.delay_seconds))
    print(json.dumps({"metadata": data["metadata"], "metrics": data["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
