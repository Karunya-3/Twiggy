"""HTTP client for communicating with the FastAPI commerce backend."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings


class BackendAPIError(Exception):
    """Raised when the FastAPI commerce backend returns an error response."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class BackendClient:
    """Thin async HTTP client forwarding the authenticated user's Bearer token."""

    def __init__(
        self,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.BACKEND_URL).rstrip("/")
        self.transport = transport

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        headers = {"Authorization": f"Bearer {token}"}
        cleaned_params = (
            {k: v for k, v in params.items() if v is not None} if params else None
        )
        async with httpx.AsyncClient(
            base_url=self.base_url,
            transport=self.transport,
            timeout=15.0,
        ) as client:
            resp = await client.request(
                method,
                path,
                headers=headers,
                params=cleaned_params,
                json=json_body,
            )

        if resp.status_code >= 400:
            try:
                body = resp.json()
                detail = str(body.get("detail") or resp.text)
            except Exception:
                detail = resp.text or f"Backend returned HTTP {resp.status_code}"
            raise BackendAPIError(resp.status_code, detail)

        return resp.json()


_default_backend_client = BackendClient()


def get_backend_client() -> BackendClient:
    return _default_backend_client


def set_backend_client(client: BackendClient) -> None:
    global _default_backend_client
    _default_backend_client = client
