"""Tests for Genie AI Agent: NLU, safety guardrails, persistence, streaming, and resilience."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from agent.agent import GenieAgent
from agent.conversation_manager import ConversationManager, sanitize_for_storage
from agent.gemini_client import GeminiClient, GeminiQuotaExhaustedError
from agent.intent_parser import parse_user_intent
from agent.prompts import build_system_prompt
from app.api.deps import get_db
from app.api.routes.agent import get_genie_agent
from app.main import create_app
from tests.test_commerce_api import InMemoryDB, _register_user


def test_intent_parser_extracts_constraints_and_enforces_profile() -> None:
    profile = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "default_budget": 500,
    }
    parsed = parse_user_intent(
        "Order something spicy under 300 rupees in 30 minutes. I am vegetarian and allergic to peanuts.",
        user_profile=profile,
    )
    assert parsed.effective_diet == "veg"
    assert "peanut" in parsed.effective_allergens
    assert parsed.spice_preference == 4
    assert parsed.budget == 300.0
    assert parsed.effective_budget == 300.0
    assert parsed.max_eta_minutes == 30

    # Ambiguous second restaurant when none in context
    ambig = parse_user_intent("Order from the second restaurant", user_profile=profile, context={})
    assert ambig.intent == "clarify_needed"
    assert ambig.clarification_question is not None

    # Vague approval vs explicit approval when preview is active
    vague = parse_user_intent(
        "looks good",
        user_profile=profile,
        context={"active_confirmation_id": "cfm_123"},
    )
    assert vague.intent == "clarify_needed"
    assert vague.is_vague_approval is True

    explicit = parse_user_intent(
        "Yes, place the order",
        user_profile=profile,
        context={"active_confirmation_id": "cfm_123"},
    )
    assert explicit.intent == "confirm_order"
    assert explicit.is_explicit_approval is True


def test_conversation_manager_redacts_secrets_and_compacts() -> None:
    redacted = sanitize_for_storage(
        {"token": "secret-jwt", "dish_id": "D0001", "nested": {"authorization": "Bearer x"}}
    )
    assert redacted["token"] == "[REDACTED]"
    assert redacted["nested"]["authorization"] == "[REDACTED]"
    assert redacted["dish_id"] == "D0001"


@pytest.mark.asyncio
async def test_conversation_persistence_ownership_and_compaction() -> None:
    db = InMemoryDB()
    mgr = ConversationManager(db)  # type: ignore[arg-type]
    conv = await mgr.get_or_create("usr_1", "conv_test")

    # Append 25 messages -> should compact to CONVERSATION_MAX_MESSAGES (20) + summary
    msgs = [{"role": "user", "content": f"Message {i}"} for i in range(25)]
    updated = await mgr.append_entries(
        user_id="usr_1",
        conversation_id=conv["conversation_id"],
        new_messages=msgs,
    )
    assert len(updated["messages"]) == 20
    assert "Message 0" in updated["summary"]

    # Cross-user conversation access returns None
    assert await mgr.get_conversation("usr_2", "conv_test") is None


@pytest.mark.asyncio
async def test_gemini_client_stops_on_daily_quota_exhausted() -> None:
    client = GeminiClient(api_key="fake-key", model="gemini-2.5-flash", max_retries=2)
    mock_models = MagicMock()
    mock_models.generate_content.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: You exceeded your current quota per day."
    )
    client._client = SimpleNamespace(models=mock_models)  # type: ignore[assignment]

    with pytest.raises(GeminiQuotaExhaustedError):
        await client.generate(
            contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])],
            system_instruction="sys",
        )
    # Must not retry endlessly on daily quota exhaustion
    assert mock_models.generate_content.call_count == 1


@pytest.mark.asyncio
async def test_genie_agent_confirmation_guardrail_and_streaming_trace() -> None:
    db = InMemoryDB()
    conv_mgr = ConversationManager(db)  # type: ignore[arg-type]

    # Mock GeminiClient:
    # Turn 1: calls search_restaurants, then responds with recommendation
    # Turn 2: calls preview_order, then presents preview
    # Turn 3 (vague "looks good"): clarifies without calling place_order
    # Turn 4 (explicit "Yes, place the order"): calls place_order -> succeeds
    fc_search = SimpleNamespace(name="search_restaurants", args={"city": "Bengaluru"})
    fc_preview = SimpleNamespace(name="preview_order", args={})
    fc_place = SimpleNamespace(name="place_order", args={"confirmation_id": "cfm_abc"})

    gemini_responses = [
        SimpleNamespace(
            function_calls=[fc_search],
            candidates=[SimpleNamespace(content=types.Content(role="model", parts=[]))],
            text="",
        ),
        SimpleNamespace(
            function_calls=[],
            candidates=[],
            text="I found Chaat Hub 1 in Bengaluru.",
        ),
        SimpleNamespace(
            function_calls=[fc_preview],
            candidates=[SimpleNamespace(content=types.Content(role="model", parts=[]))],
            text="",
        ),
        SimpleNamespace(
            function_calls=[],
            candidates=[],
            text="Preview ready: Total INR 150. Reply 'Yes, place the order' to confirm.",
        ),
        SimpleNamespace(
            function_calls=[fc_place],
            candidates=[SimpleNamespace(content=types.Content(role="model", parts=[]))],
            text="",
        ),
        SimpleNamespace(
            function_calls=[],
            candidates=[],
            text="Your order ord_123 has been placed!",
        ),
    ]
    mock_gemini = MagicMock()
    mock_gemini.generate = AsyncMock(side_effect=gemini_responses)

    from contextlib import asynccontextmanager

    mock_tools = MagicMock()
    mock_tools.list_gemini_tools = AsyncMock(return_value=[])

    @asynccontextmanager
    async def _fake_session(_token: str):
        yield None

    mock_tools.session = _fake_session

    async def fake_call_tool(*, token: str, tool_name: str, arguments: dict, session=None):
        if tool_name == "search_restaurants":
            return {
                "restaurants": [{"restaurant_id": "R001", "name": "Chaat Hub 1"}],
                "total": 1,
            }
        if tool_name == "preview_order":
            return {
                "confirmation_id": "cfm_abc",
                "restaurant_id": "R001",
                "items": [],
                "total_amount": 150.0,
                "delivery_address": "MG Road",
                "expires_at": "2026-12-21T12:00:00Z",
            }
        if tool_name == "place_order":
            return {
                "order_id": "ord_123",
                "restaurant_id": "R001",
                "items": [],
                "total_price": 150.0,
                "status": "PLACED",
                "delivery_address": "MG Road",
                "created_at": "2026-12-21T11:55:00Z",
                "updated_at": "2026-12-21T11:55:00Z",
            }
        return {}

    mock_tools.call_tool = AsyncMock(side_effect=fake_call_tool)

    agent = GenieAgent(
        gemini_client=mock_gemini,
        conversation_manager=conv_mgr,
        tool_executor=mock_tools,
    )
    user = {"user_id": "usr_1", "city": "Bengaluru", "diet": "veg", "allergens": []}

    # Turn 1: search
    events1 = [
        e
        async for e in agent.run_turn_stream(
            user=user,
            token="secret-token",
            user_message="Show me restaurants in Bengaluru",
            conversation_id="conv_1",
        )
    ]
    assert [e["type"] for e in events1] == [
        "tool_call_started",
        "tool_call_completed",
        "assistant_chunk",
    ]
    assert "secret-token" not in str(events1)

    # Turn 2: preview_order
    events2 = [
        e
        async for e in agent.run_turn_stream(
            user=user,
            token="secret-token",
            user_message="Preview my order",
            conversation_id="conv_1",
        )
    ]
    assert "order_preview_created" in [e["type"] for e in events2]

    # Turn 3: vague "looks good" -> asks explicit confirmation without calling place_order
    events3 = [
        e
        async for e in agent.run_turn_stream(
            user=user,
            token="secret-token",
            user_message="looks good",
            conversation_id="conv_1",
        )
    ]
    assert events3[0]["type"] == "clarification_required"

    # Turn 4: explicit approval -> places order
    events4 = [
        e
        async for e in agent.run_turn_stream(
            user=user,
            token="secret-token",
            user_message="Yes, place the order",
            conversation_id="conv_1",
        )
    ]
    assert "order_placed" in [e["type"] for e in events4]


def test_agent_sse_endpoint_auth_and_streaming() -> None:
    db = InMemoryDB()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db

    mock_agent = MagicMock()

    async def fake_stream(**_kwargs):
        yield {"type": "assistant_chunk", "data": {"conversation_id": "c1", "text": "Hello!"}}

    mock_agent.run_turn_stream = fake_stream
    app.dependency_overrides[get_genie_agent] = lambda: mock_agent

    with (
        patch("app.main.connect_to_mongo", new=AsyncMock(return_value=db)),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
    ):
        with TestClient(app) as client:
            assert (
                client.post("/api/agent/chat", json={"message": "hi"}).status_code
                == 401
            )
            token = _register_user(client, email="chat@example.com")
            resp = client.post(
                "/api/agent/chat",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": "Order something good"},
            )
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            assert "event: assistant_chunk" in resp.text


def test_system_prompt_contains_profile_and_untrusted_data_rules() -> None:
    prompt = build_system_prompt(
        {"city": "Pune", "diet": "jain", "allergens": ["peanut"], "default_budget": 400}
    )
    assert "Diet: jain" in prompt
    assert "UNTRUSTED DATA" in prompt
    assert "place_order" in prompt
