from pathlib import Path

from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken

from tests.unit.base import ApiTestCase
from waymark.mcp.tools.claims import ClaimTools
from waymark.mcp.tools.meta import MetaTools
from waymark.mcp.tools.tasks import TaskTools


class TestMcpTools(ApiTestCase):
    def test_whoami_create_claim_update(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        owner = self.boot_owner(tmp_path, monkeypatch)
        raw, token_id = self.mint_api_token(user_id=owner["id"], name="mcp-tools")
        self._set_access(raw, token_id=token_id, user_id=owner["id"], email=owner["email"])
        try:
            who = MetaTools().whoami()
            assert who["email"] == owner["email"]

            created = TaskTools().create_task(
                title="MCP hosted proof",
                description="in-process tool",
                priority=2,
                due_at="2026-12-24T14:00:00Z",
                duration_minutes=45,
                external_id="demo:mcp-hosted",
            )
            assert created.get("error") is not True
            assert created["duration_minutes"] == 45
            task_id = created["id"]

            claimed = ClaimTools().claim_task(task_id, lease_seconds=120)
            assert claimed.get("error") is not True
            assert claimed["claimed_by_token_id"] == token_id

            updated = TaskTools().update_task(
                task_id, description="updated under lease", duration_minutes=60
            )
            assert updated.get("error") is not True
            assert updated["description"] == "updated under lease"
            assert updated["duration_minutes"] == 60
            cleared = TaskTools().update_task(
                task_id, clear_duration_minutes=True
            )
            assert cleared.get("error") is not True
            assert cleared["duration_minutes"] is None

            released = ClaimTools().release_task(task_id)
            assert released.get("error") is not True
            assert released["claimed_by_token_id"] is None
        finally:
            auth_context_var.set(None)

    def test_update_without_claim_is_409(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        owner = self.boot_owner(tmp_path, monkeypatch)
        raw, token_id = self.mint_api_token(user_id=owner["id"], name="mcp-409")
        self._set_access(raw, token_id=token_id, user_id=owner["id"], email=owner["email"])
        try:
            created = TaskTools().create_task(title="needs claim")
            task_id = created["id"]
            result = TaskTools().update_task(task_id, description="no lease")
            assert result["error"] is True
            assert result["status"] == 409
        finally:
            auth_context_var.set(None)

    @staticmethod
    def _set_access(
        raw: str, *, token_id: int, user_id: int, email: str
    ) -> None:
        access = AccessToken(
            token=raw,
            client_id=f"waymark-token:{token_id}",
            scopes=[],
            claims={
                "token_id": token_id,
                "user_id": user_id,
                "email": email,
            },
        )
        auth_context_var.set(AuthenticatedUser(access))
