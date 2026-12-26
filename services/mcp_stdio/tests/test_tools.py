import json

import httpx
import pytest

from waymark_mcp.config import Settings
from waymark_mcp.http_gateway import HttpGateway
from waymark_mcp.server import WaymarkMcpServer
from waymark_mcp.tools.claims import ClaimTools
from waymark_mcp.tools.meta import MetaTools
from waymark_mcp.tools.tasks import TaskTools


def _gateway_with(handler) -> HttpGateway:
    gateway = HttpGateway("http://waymark.test", "dkt_x")
    gateway._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://waymark.test",
        headers={"Authorization": "Bearer dkt_x", "Accept": "application/json"},
    )
    return gateway


def test_whoami_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/auth/me"
        return httpx.Response(200, json={"id": 1, "email": "ops@example.com"})

    tools = MetaTools(_gateway_with(handler))
    assert tools.whoami()["email"] == "ops@example.com"


def test_claim_then_update_paths() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.url.path.endswith("/claim"):
            return httpx.Response(200, json={"id": "abc", "claimed_by_token_id": 9})
        if request.method == "PATCH":
            return httpx.Response(200, json={"id": "abc", "title": "Done work"})
        return httpx.Response(500, text="unexpected")

    http = _gateway_with(handler)
    claims = ClaimTools(http)
    tasks = TaskTools(http)
    assert claims.claim_task("abc", lease_seconds=120)["claimed_by_token_id"] == 9
    assert tasks.update_task("abc", title="Done work")["title"] == "Done work"
    assert seen == [
        ("POST", "/api/tasks/abc/claim"),
        ("PATCH", "/api/tasks/abc"),
    ]
    http.close()


def test_create_and_update_send_duration_minutes() -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content.decode()))
        return httpx.Response(200, json={"id": "abc", "duration_minutes": 45})

    tools = TaskTools(_gateway_with(handler))
    created = tools.create_task(
        title="Demo review",
        due_at="2026-12-24T14:00:00Z",
        duration_minutes=45,
    )
    assert created["duration_minutes"] == 45
    updated = tools.update_task("abc", duration_minutes=60)
    assert updated["id"] == "abc"
    cleared = tools.update_task("abc", clear_duration_minutes=True)
    assert cleared["id"] == "abc"
    assert bodies[0]["duration_minutes"] == 45
    assert bodies[1]["duration_minutes"] == 60
    assert bodies[2]["clear_duration_minutes"] is True


def test_lease_error_is_structured() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, text='{"detail":"Active claim required"}')

    tools = TaskTools(_gateway_with(handler))
    result = tools.set_task_status("abc", status="done")
    assert result["error"] is True
    assert result["status"] == 409
    assert "claim" in (result.get("hint") or "").lower()


def test_server_registers_expected_tools() -> None:
    app = WaymarkMcpServer(Settings(api_url="http://waymark.test", api_token="dkt_x"))
    names = sorted(t.name for t in app.mcp._tool_manager.list_tools())
    for required in (
        "whoami",
        "list_tasks",
        "list_inbox",
        "get_task",
        "create_task",
        "update_task",
        "set_task_status",
        "reorder_task",
        "claim_task",
        "heartbeat_task",
        "release_task",
        "list_comments",
        "add_comment",
        "update_comment",
        "delete_comment",
        "list_artifacts",
        "create_artifact",
        "get_artifact",
        "get_artifact_content",
    ):
        assert required in names, required
    app._http.close()


def test_settings_require_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAYMARK_API_URL", raising=False)
    monkeypatch.delenv("WAYMARK_API_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        Settings.from_env()


def test_list_tasks_wraps_array() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tasks"
        return httpx.Response(200, json=[{"id": "a"}, {"id": "b"}])

    tools = TaskTools(_gateway_with(handler))
    assert tools.list_tasks() == {"items": [{"id": "a"}, {"id": "b"}]}
