"""Isolated Google Gemini API client with free-tier resilience."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import get_settings

logger = logging.getLogger("twiggy.agent.gemini")


class GeminiError(Exception):
    """Base error for Gemini API failures."""


class GeminiQuotaExhaustedError(GeminiError):
    """Raised when daily or hard quota is exhausted (do not retry endlessly)."""


class GeminiRateLimitError(GeminiError):
    """Raised when transient rate limits persist after bounded retries."""


class GeminiClient:
    """Wrapper around the official Google Gen AI SDK (google-genai)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.GEMINI_TIMEOUT_SECONDS
        )
        self.max_retries = (
            max_retries if max_retries is not None else settings.GEMINI_MAX_RETRIES
        )
        self._client: genai.Client | None = None
        self.usage_history: list[dict[str, int]] = []

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise GeminiError(
                "GEMINI_API_KEY is not configured. Set it in backend/.env to use Genie."
            )
        if self._client is None:
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(
                    timeout=int(self.timeout_seconds * 1000)
                ),
            )
        return self._client

    @staticmethod
    def _is_daily_quota_error(message: str) -> bool:
        lowered = message.lower()
        return (
            "daily" in lowered
            or "per day" in lowered
            or "limit: 0" in lowered
            or "exceeded your current quota" in lowered
        )

    @staticmethod
    def _is_transient_rate_limit(exc: Exception) -> bool:
        if isinstance(exc, genai_errors.APIError):
            if getattr(exc, "code", None) in (429, 503):
                return True
        msg = str(exc).lower()
        return "429" in msg or "rate limit" in msg or "resource_exhausted" in msg

    async def generate(
        self,
        *,
        contents: list[types.Content],
        system_instruction: str,
        tools: list[types.Tool] | None = None,
        temperature: float = 0.2,
    ) -> types.GenerateContentResponse:
        """Call Gemini generate_content with bounded retries and latency/usage logging."""
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            temperature=temperature,
        )

        attempt = 0
        while True:
            start = time.perf_counter()
            try:
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=self.model,
                    contents=contents,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - start) * 1000, 1)
                usage = getattr(response, "usage_metadata", None)
                prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0 if usage else 0
                output_tokens = getattr(usage, "candidates_token_count", 0) or 0 if usage else 0
                total_tokens = getattr(usage, "total_token_count", 0) or 0 if usage else 0
                self.usage_history.append(
                    {
                        "prompt_tokens": int(prompt_tokens),
                        "output_tokens": int(output_tokens),
                        "total_tokens": int(total_tokens),
                    }
                )
                logger.info(
                    "gemini.generate model=%s latency_ms=%s total_tokens=%s",
                    self.model,
                    latency_ms,
                    total_tokens,
                )
                return response
            except Exception as exc:
                latency_ms = round((time.perf_counter() - start) * 1000, 1)
                msg = str(exc)
                if self._is_daily_quota_error(msg):
                    logger.warning(
                        "gemini.quota_exhausted model=%s latency_ms=%s",
                        self.model,
                        latency_ms,
                    )
                    raise GeminiQuotaExhaustedError(
                        "Gemini API daily quota is exhausted. Please try again later or configure another key/model."
                    ) from exc

                if self._is_transient_rate_limit(exc) and attempt < self.max_retries:
                    backoff = 1.0 * (2**attempt)
                    attempt += 1
                    logger.warning(
                        "gemini.rate_limit_retry attempt=%d backoff_s=%.1f model=%s",
                        attempt,
                        backoff,
                        self.model,
                    )
                    await asyncio.sleep(backoff)
                    continue

                if self._is_transient_rate_limit(exc):
                    raise GeminiRateLimitError(
                        "Gemini API is temporarily rate-limited. Please wait a moment and try again."
                    ) from exc

                logger.exception("gemini.error model=%s: %s", self.model, exc)
                raise GeminiError(
                    "The AI assistant encountered an upstream error. Please try again."
                ) from exc
