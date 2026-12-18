import json
from datetime import UTC, datetime, timedelta

from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.api.admin.admin_path_anonymizer import AdminPathAnonymizer
from waymark.db import database
from waymark.mcp.tools.meta import MetaTools
from waymark.models import Task

FORBIDDEN_KEYS = {
    "email",
    "display_name",
    "user_id",
    "token_id",
    "token_name",
    "client_ip",
    "user_agent",
    "title",
}


def _walk_keys(value: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        keys.update(value.keys())
        for child in value.values():
            keys.update(_walk_keys(child))
    elif isinstance(value, list):
        for child in value:
            keys.update(_walk_keys(child))
    return keys


class TestAdminUsage(ApiTestCase):
    def test_admin_usage_requires_users_admin(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/admin/usage", expect_status=401)
        self.bootstrap_owner()
        self.http.get("/api/admin/usage")
        self.logout()
        self.create_member()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.get("/api/admin/usage", expect_status=403)

    def test_admin_usage_is_aggregate_and_omits_identity(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        task_id = self.http.post(
            "/api/tasks", json={"title": "Secret launch plan"}, expect_status=201
        ).json()["id"]
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "internal note"},
            expect_status=201,
        )

        body = self.http.get("/api/admin/usage?window_days=7").json()
        assert body["users_count"] >= 1
        assert body["tasks_total"] >= 1
        assert body["comments_in_window"] >= 1
        assert body["events_in_window"] >= 1
        assert body["mcp_calls_in_window"] == 0
        assert body["mcp_top_tools"] == []
        assert len(body["mcp_calls_by_day"]) == 7
        dumped = json.dumps(body)
        assert "ops@example.com" not in dumped
        assert "Secret launch plan" not in dumped
        assert "Ops" not in dumped
        leaked = FORBIDDEN_KEYS.intersection(_walk_keys(body))
        assert not leaked, leaked

    def _expire_claim(self, public_id: str) -> None:
        db = database.SessionLocal()
        try:
            task = db.scalar(select(Task).where(Task.public_id == public_id))
            assert task is not None
            task.claim_expires_at = datetime.now(UTC) - timedelta(minutes=5)
            db.commit()
        finally:
            db.close()

    def test_admin_usage_counts_active_and_expired_claims(
        self, tmp_path, monkeypatch
    ) -> None:
        owner = self.boot_owner(tmp_path, monkeypatch)
        raw, _ = self.mint_api_token(user_id=owner["id"])
        task_ids = []
        for title in ("Active claim", "Stale claim"):
            task_ids.append(
                self.http.post(
                    "/api/tasks", json={"title": title}, expect_status=201
                ).json()["id"]
            )
        for task_id in task_ids:
            self.http.post(
                f"/api/tasks/{task_id}/claim",
                json={"lease_seconds": 600},
                headers=self.bearer(raw),
            )
        self._expire_claim(task_ids[1])

        body = self.http.get("/api/admin/usage?window_days=7").json()
        assert body["claims_active"] == 1
        assert body["claims_expired"] == 1

    def test_admin_usage_includes_anonymized_mcp_tools(
        self, tmp_path, monkeypatch
    ) -> None:
        owner = self.boot_owner(tmp_path, monkeypatch)
        raw, token_id = self.mint_api_token(user_id=owner["id"], name="mcp-usage")
        access = AccessToken(
            token=raw,
            client_id=f"waymark-token:{token_id}",
            scopes=[],
            claims={
                "token_id": token_id,
                "user_id": owner["id"],
                "email": owner["email"],
            },
        )
        auth_context_var.set(AuthenticatedUser(access))
        try:
            who = MetaTools().whoami()
            assert who.get("error") is not True
            MetaTools().whoami()
        finally:
            auth_context_var.set(None)

        body = self.http.get("/api/admin/usage?window_days=7").json()
        assert body["mcp_calls_in_window"] == 2
        assert body["mcp_top_tools"][0]["key"] == "whoami"
        assert body["mcp_top_tools"][0]["count"] == 2
        assert any(row["key"] == "2xx" and row["count"] == 2 for row in body["mcp_status_mix"])
        dumped = json.dumps(body)
        assert "mcp-usage" not in dumped
        assert owner["email"] not in dumped
        leaked = FORBIDDEN_KEYS.intersection(_walk_keys(body))
        assert not leaked, leaked


def test_path_anonymizer_strips_ids() -> None:
    anonymizer = AdminPathAnonymizer()
    assert (
        anonymizer.anonymize("/api/tasks/AbCdEfGhIjKl/comments/42")
        == "/api/tasks/:id/comments/:id"
    )
    assert anonymizer.anonymize("/api/health") == "/api/health"