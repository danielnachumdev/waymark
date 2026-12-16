from pathlib import Path

from tests.unit.base import ApiTestCase
from waymark.main import create_app


class TestMcpHttp(ApiTestCase):
    def test_mcp_requires_bearer(self, tmp_path: Path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        # Fresh app so MCP mount uses the test DB settings.
        client = self.fresh_client()
        response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert response.status_code in {401, 403}

    def test_health_still_works_with_mcp_mounted(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        assert self.http.get("/api/health").json()["status"] == "ok"
        # create_app includes MCP mount
        assert any(
            getattr(route, "path", None) == ""
            or type(route).__name__ == "Mount"
            for route in create_app().routes
        )
