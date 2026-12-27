"""Genie AI Agent orchestrator combining Gemini tool-calling with MCP tools."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

from google.genai import types

from agent.conversation_manager import ConversationManager
from agent.gemini_client import (
    GeminiClient,
    GeminiError,
    GeminiQuotaExhaustedError,
    GeminiRateLimitError,
)
from agent.intent_parser import parse_user_intent
from agent.prompts import build_system_prompt
from agent.response_formatter import make_event
from agent.tool_executor import MCPToolExecutor
from app.repositories.preference_repo import PreferenceRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.services.preference_service import PreferenceService

MAX_TOOL_STEPS = 8


def _build_gemini_history(
    stored_messages: list[dict[str, Any]], user_message: str
) -> list[types.Content]:
    contents: list[types.Content] = []
    for m in stored_messages:
        role = m.get("role")
        text = str(m.get("content") or "").strip()
        if role in {"user", "assistant"} and text:
            gemini_role = "user" if role == "user" else "model"
            contents.append(
                types.Content(role=gemini_role, parts=[types.Part.from_text(text=text)])
            )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
    )
    return contents


class GenieAgent:
    """Orchestrates multi-turn NLU, Gemini tool calling, safety guardrails, and streaming."""

    def __init__(
        self,
        *,
        gemini_client: GeminiClient,
        conversation_manager: ConversationManager,
        tool_executor: MCPToolExecutor,
    ) -> None:
        self.gemini = gemini_client
        self.conversations = conversation_manager
        self.tools = tool_executor

    async def run_turn_stream(
        self,
        *,
        user: dict[str, Any],
        token: str,
        user_message: str,
        conversation_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Execute one conversation turn and yield structured trace/message events."""
        user_id = user["user_id"]
        conv = await self.conversations.get_or_create(user_id, conversation_id)
        cid = conv["conversation_id"]
        context = dict(conv.get("context", {}))

        parsed = parse_user_intent(
            user_message, user_profile=user, context=context
        )

        # Deterministic clarification before calling unnecessary tools
        if parsed.intent == "clarify_needed" and parsed.clarification_question:
            question = parsed.clarification_question
            yield make_event(
                "clarification_required",
                {"conversation_id": cid, "question": question, "missing": parsed.missing_information},
            )
            yield make_event(
                "assistant_chunk",
                {"conversation_id": cid, "text": question},
            )
            await self.conversations.append_entries(
                user_id=user_id,
                conversation_id=cid,
                new_messages=[
                    {"role": "user", "content": user_message},
                    {"role": "assistant", "content": question},
                ],
            )
            return

        try:
            async with self.tools.session(token) as mcp_session:
                gemini_tools = await self.tools.list_gemini_tools(
                    token, session=mcp_session
                )
                async for evt in self._run_tool_loop(
                    user=user,
                    token=token,
                    user_message=user_message,
                    cid=cid,
                    conv=conv,
                    context=context,
                    parsed=parsed,
                    gemini_tools=gemini_tools,
                    mcp_session=mcp_session,
                ):
                    yield evt
        except Exception as exc:
            sub = getattr(exc, "exceptions", None)
            detail = "; ".join(f"{type(e).__name__}: {e}" for e in sub) if sub else str(exc)
            msg = "Unable to connect to the ordering tools right now. Please try again."
            now = datetime.now(timezone.utc)
            await self.conversations.append_entries(
                user_id=user_id,
                conversation_id=cid,
                new_messages=[
                    {"role": "user", "content": user_message, "timestamp": now},
                    {"role": "assistant", "content": msg, "timestamp": now},
                ],
            )
            yield make_event("tool_call_failed", {"tool": "list_tools", "error": detail})
            yield make_event("assistant_chunk", {"conversation_id": cid, "text": msg})

    async def _run_tool_loop(
        self,
        *,
        user: dict[str, Any],
        token: str,
        user_message: str,
        cid: str,
        conv: dict[str, Any],
        context: dict[str, Any],
        parsed: Any,
        gemini_tools: list[types.Tool],
        mcp_session: Any,
    ) -> AsyncIterator[dict[str, Any]]:
        user_id = user["user_id"]

        learned_prefs: dict[str, Any] | None = None
        db = getattr(self.conversations.col, "database", None)
        if db is not None:
            try:
                learned_prefs = await PreferenceService(
                    PreferenceRepository(db), RestaurantRepository(db)
                ).get_preferences(user_id)
            except Exception:
                learned_prefs = None

        system_instruction = build_system_prompt(
            user,
            conversation_summary=conv.get("summary", ""),
            active_confirmation_id=context.get("active_confirmation_id"),
            learned_preferences=learned_prefs,
        )
        contents = _build_gemini_history(conv.get("messages", []), user_message)
        recorded_messages: list[dict[str, Any]] = [
            {"role": "user", "content": user_message, "timestamp": datetime.now(timezone.utc)}
        ]

        final_text = ""
        for _step in range(MAX_TOOL_STEPS):
            try:
                response = await self.gemini.generate(
                    contents=contents,
                    system_instruction=system_instruction,
                    tools=gemini_tools,
                )
            except (GeminiQuotaExhaustedError, GeminiRateLimitError, GeminiError) as exc:
                final_text = str(exc)
                yield make_event("assistant_chunk", {"conversation_id": cid, "text": final_text})
                recorded_messages.append({"role": "assistant", "content": final_text})
                await self.conversations.append_entries(
                    user_id=user_id,
                    conversation_id=cid,
                    new_messages=recorded_messages,
                    context_updates=context,
                )
                return

            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                final_text = (getattr(response, "text", None) or "").strip()
                if not final_text:
                    final_text = "How else can I help with your order?"
                break

            # Append model turn with its function calls
            candidate_content = (
                response.candidates[0].content
                if getattr(response, "candidates", None)
                else None
            )
            if candidate_content is not None:
                contents.append(candidate_content)

            function_response_parts: list[types.Part] = []
            for fc in function_calls:
                fn_name = str(fc.name)
                fn_args = dict(fc.args or {})
                fn_args.pop("user_id", None)

                yield make_event(
                    "tool_call_started",
                    {"conversation_id": cid, "tool": fn_name, "arguments": fn_args},
                )

                # Hard confirmation guardrail on place_order
                if fn_name == "place_order":
                    active_cfm = context.get("active_confirmation_id")
                    if not active_cfm or not parsed.is_explicit_approval:
                        err = (
                            "Order placement blocked: explicit user approval of a current "
                            "order preview (confirmation_id) is required before calling place_order."
                        )
                        result = {"error": err}
                        yield make_event(
                            "tool_call_failed",
                            {"conversation_id": cid, "tool": fn_name, "error": err},
                        )
                        recorded_messages.append(
                            {
                                "role": "tool",
                                "content": err,
                                "tool_call_name": fn_name,
                                "tool_arguments": fn_args,
                                "tool_result": result,
                            }
                        )
                        function_response_parts.append(
                            types.Part.from_function_response(name=fn_name, response=result)
                        )
                        continue
                    fn_args["confirmation_id"] = active_cfm

                try:
                    result = await self.tools.call_tool(
                        token=token,
                        tool_name=fn_name,
                        arguments=fn_args,
                        session=mcp_session,
                    )
                except Exception as exc:
                    result = {"error": str(exc)}
                    yield make_event(
                        "tool_call_failed",
                        {"conversation_id": cid, "tool": fn_name, "error": str(exc)},
                    )
                else:
                    if "error" in result:
                        yield make_event(
                            "tool_call_failed",
                            {"conversation_id": cid, "tool": fn_name, "error": result["error"]},
                        )
                    else:
                        yield make_event(
                            "tool_call_completed",
                            {"conversation_id": cid, "tool": fn_name, "result": result},
                        )
                        # Update multi-turn context & emit domain events
                        if fn_name == "search_restaurants":
                            context["last_restaurants"] = [
                                {"id": r["restaurant_id"], "name": r["name"]}
                                for r in result.get("restaurants", [])
                            ]
                        elif fn_name == "get_menu":
                            context["last_dishes"] = [
                                {"id": d["id"], "name": d["name"], "price": d["price"]}
                                for d in result.get("dishes", [])
                            ]
                        elif fn_name == "add_to_cart":
                            context["last_cart_items"] = result.get("items", [])
                            context["active_confirmation_id"] = None
                            yield make_event("cart_updated", {"conversation_id": cid, "cart": result})
                        elif fn_name == "view_cart":
                            context["last_cart_items"] = result.get("items", [])
                        elif fn_name == "preview_order":
                            context["active_confirmation_id"] = result.get("confirmation_id")
                            yield make_event(
                                "order_preview_created", {"conversation_id": cid, "preview": result}
                            )
                        elif fn_name == "place_order":
                            context["last_order_id"] = result.get("order_id")
                            context["active_confirmation_id"] = None
                            context["last_cart_items"] = []
                            yield make_event(
                                "order_placed", {"conversation_id": cid, "order": result}
                            )

                recorded_messages.append(
                    {
                        "role": "tool",
                        "content": "",
                        "tool_call_name": fn_name,
                        "tool_arguments": fn_args,
                        "tool_result": result,
                    }
                )
                function_response_parts.append(
                    types.Part.from_function_response(name=fn_name, response=result)
                )

            contents.append(types.Content(role="user", parts=function_response_parts))

        if not final_text:
            final_text = "I completed the tool steps. Let me know how you would like to proceed."

        yield make_event(
            "assistant_chunk", {"conversation_id": cid, "text": final_text}
        )
        recorded_messages.append({"role": "assistant", "content": final_text})
        await self.conversations.append_entries(
            user_id=user_id,
            conversation_id=cid,
            new_messages=recorded_messages,
            context_updates=context,
        )
