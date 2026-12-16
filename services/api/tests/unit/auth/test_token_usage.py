from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.db import database
from waymark.models import ApiTokenRequestLog
from waymark.security import api_token_hasher


class TestTokenUsage(ApiTestCase):
    def _mint_agent(self) -> tuple[str, int]:
        roles = self.http.get("/api/tokens/roles").json()
        agent_role_id = next(r["id"] for r in roles if r["name"] == "agent_worker")
        body = self.http.post(
            "/api/tokens",
            json={"name": "demo-agent", "role_id": agent_role_id},
            expect_status=201,
        ).json()
        return body["token"], body["id"]

    def test_bearer_requests_are_recorded_and_listed(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        raw, token_id = self._mint_agent()

        self.http.get(
            "/api/tasks",
            headers={
                **self.bearer(raw),
                "X-Forwarded-For": "192.0.2.10",
                "User-Agent": "demo-agent/1.0",
            },
        )

        session = database.session()
        try:
            rows = list(
                session.scalars(
                    select(ApiTokenRequestLog).where(
                        ApiTokenRequestLog.token_id == token_id
                    )
                ).all()
            )
            assert len(rows) == 1
            row = rows[0]
            assert row.method == "GET"
            assert row.path == "/api/tasks"
            assert row.status_code == 200
            assert row.client_ip == "192.0.2.10"
            assert row.user_agent == "demo-agent/1.0"
            assert raw not in (row.path or "")
            assert "Authorization" not in (row.user_agent or "")
            assert row.client_ip != raw
            assert api_token_hasher.hash(raw) != (row.user_agent or "")
        finally:
            session.close()

        body = self.http.get(f"/api/tokens/{token_id}/usage?window_days=7").json()
        assert body["total_requests"] == 1
        assert body["granularity"] == "day"
        assert sum(b["count"] for b in body["requests_by_bucket"]) == 1
        assert body["status_mix"] == [{"status_class": "2xx", "count": 1}]
        assert body["top_paths"][0]["path"] == "/api/tasks"

        page = self.http.get(f"/api/tokens/{token_id}/requests?limit=20").json()
        assert page["total"] == 1
        assert page["has_more"] is False
        item = page["items"][0]
        assert item["method"] == "GET"
        assert item["path"] == "/api/tasks"
        assert item["status_code"] == 200
        assert item["client_ip"] == "192.0.2.10"
        assert item["user_agent"] == "demo-agent/1.0"
        assert "token" not in item
        assert raw not in str(item)

    def test_usage_works_for_any_owned_token_scope(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        raw, token_id = self._mint_agent()

        self.http.get(
            f"/api/tokens/{token_id}/usage",
            headers=self.bearer(raw),
            expect_status=403,
        )

        self.http.get("/api/auth/me", headers=self.bearer(raw))
        usage = self.http.get(f"/api/tokens/{token_id}/usage").json()
        assert usage["total_requests"] >= 1

    def test_usage_unknown_token_is_404(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.get("/api/tokens/999/usage", expect_status=404)
        self.http.get("/api/tokens/999/requests", expect_status=404)

    def test_retention_caps_rows_per_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(
            tmp_path,
            monkeypatch,
            extra_env={
                "TOKEN_USAGE_LOG_MAX_ROWS_PER_TOKEN": "2",
                "TOKEN_USAGE_LOG_RETENTION_DAYS": "14",
            },
        )
        self.bootstrap_owner()
        raw, token_id = self._mint_agent()
        headers = self.bearer(raw)
        for _ in range(4):
            self.http.get("/api/tasks", headers=headers)

        session = database.session()
        try:
            count = len(
                list(
                    session.scalars(
                        select(ApiTokenRequestLog).where(
                            ApiTokenRequestLog.token_id == token_id
                        )
                    ).all()
                )
            )
            assert count == 2
        finally:
            session.close()

    def test_session_requests_are_not_logged(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        raw, token_id = self._mint_agent()

        self.http.get("/api/auth/me")

        session = database.session()
        try:
            count = len(
                list(
                    session.scalars(
                        select(ApiTokenRequestLog).where(
                            ApiTokenRequestLog.token_id == token_id
                        )
                    ).all()
                )
            )
            assert count == 0
        finally:
            session.close()

        self.http.get("/api/tasks", headers=self.bearer(raw))
        session = database.session()
        try:
            count = len(
                list(
                    session.scalars(
                        select(ApiTokenRequestLog).where(
                            ApiTokenRequestLog.token_id == token_id
                        )
                    ).all()
                )
            )
            assert count == 1
        finally:
            session.close()