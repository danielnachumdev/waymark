import httpx
import pytest

from waymark_mcp.http_gateway import ApiHttpError, HttpGateway


def test_get_json_success(monkeypatch: pytest.MonkeyPatch) -> None:
    gateway = HttpGateway("http://waymark.test", "dkt_x")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer dkt_x"
        assert request.url.path == "/api/auth/me"
        return httpx.Response(200, json={"email": "ops@example.com"})

    gateway._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://waymark.test",
        headers={"Authorization": "Bearer dkt_x"},
    )
    assert gateway.get("/api/auth/me") == {"email": "ops@example.com"}
    gateway.close()


def test_error_raises_api_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    gateway = HttpGateway("http://waymark.test", "dkt_x")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, text="lease required")

    gateway._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://waymark.test",
    )
    with pytest.raises(ApiHttpError) as exc:
        gateway.post("/api/tasks/abc/status", json={"status": "done"})
    assert exc.value.status == 409
    assert "lease" in exc.value.body
    gateway.close()


def test_binary_content_returns_base64() -> None:
    gateway = HttpGateway("http://waymark.test", "dkt_x")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"hello",
            headers={"content-type": "text/plain"},
        )

    gateway._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://waymark.test",
    )
    body = gateway.get("/api/tasks/t1/artifacts/1/content")
    assert body["content_type"].startswith("text/plain")
    assert body["body_base64"] == "aGVsbG8="
    gateway.close()
