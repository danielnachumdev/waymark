"""Raw HTTP transport to the Waymark API (no business vocabulary)."""

import base64
from typing import Any

import httpx


class ApiHttpError(Exception):
    """Non-2xx response from the Waymark API."""

    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}: {body[:500]}")


class HttpGateway:
    """Bearer-authenticated HTTP client. Methods are protocol-shaped only."""

    def __init__(self, base_url: str, token: str, *, timeout: float = 60.0) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            timeout=timeout,
        )

    def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, *, json: Any = None) -> Any:
        return self.request("POST", path, json=json)

    def patch(self, path: str, *, json: Any = None) -> Any:
        return self.request("PATCH", path, json=json)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        response = self._client.request(
            method.upper(),
            path if path.startswith("/") else f"/{path}",
            json=json,
            params=params,
        )
        if response.status_code >= 400:
            raise ApiHttpError(response.status_code, response.text)
        if response.status_code == 204 or not response.content:
            return {"ok": True}
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            return response.json()
        return {
            "content_type": content_type,
            "body_base64": base64.b64encode(response.content).decode("ascii"),
        }

    def close(self) -> None:
        self._client.close()
