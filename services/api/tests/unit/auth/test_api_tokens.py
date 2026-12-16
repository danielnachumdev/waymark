from tests.unit.base import ApiTestCase
from waymark.db import database
from waymark.models import ApiToken
from waymark.security import api_token_hasher


class TestApiTokens(ApiTestCase):
    def test_token_mint_list_revoke_and_bearer_auth(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        roles = self.http.get("/api/tokens/roles").json()
        role_names = {row["name"] for row in roles}
        assert "agent_worker" in role_names
        assert "owner" in role_names
        agent_role_id = next(r["id"] for r in roles if r["name"] == "agent_worker")

        created = self.http.post(
            "/api/tokens",
            json={"name": "Instinct", "role_id": agent_role_id},
            expect_status=201,
        )
        body = created.json()
        raw = body["token"]
        assert raw.startswith("dkt_")
        assert body["name"] == "Instinct"
        assert body["role_id"] == agent_role_id
        assert body["role_name"] == "agent_worker"
        assert body["revoked_at"] is None
        token_id = body["id"]

        session = database.session()
        try:
            stored = session.get(ApiToken, token_id)
            assert stored is not None
            assert stored.token_hash == api_token_hasher.hash(raw)
            assert stored.token_hash != raw
        finally:
            session.close()

        listed = self.http.get("/api/tokens").json()
        assert len(listed) == 1
        assert "token" not in listed[0]
        assert listed[0]["id"] == token_id

        me = self.http.get("/api/auth/me", headers=self.bearer(raw)).json()
        assert me["email"] == "ops@example.com"

        self.http.get("/api/tokens", headers=self.bearer(raw), expect_status=403)
        self.http.get("/api/tasks", headers=self.bearer(raw))

        revoked = self.http.post(f"/api/tokens/{token_id}/revoke").json()
        assert revoked["revoked_at"] is not None

        self.client.cookies.clear()
        self.http.get("/api/auth/me", headers=self.bearer(raw), expect_status=401)

        self.login(email=self.default_email)

        active = self.http.get("/api/tokens").json()
        assert active == []

        with_revoked = self.http.get("/api/tokens?include_revoked=true").json()
        assert len(with_revoked) == 1
        assert with_revoked[0]["revoked_at"] is not None

    def test_token_rejects_unassignable_role_and_requires_auth(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/tokens", expect_status=401)

        self.bootstrap_owner()
        bogus = self.http.post(
            "/api/tokens", json={"name": "x", "role_id": 999999}, expect_status=400
        )
        assert "Unknown role_id" in bogus.json()["detail"]

        plain = self.http.post("/api/tokens", json={"name": "full"}, expect_status=201)
        assert plain.json()["role_id"] is None
        raw = plain.json()["token"]

        listed = self.http.get("/api/tokens", headers=self.bearer(raw)).json()
        assert len(listed) >= 1

    def test_revoke_unknown_token_is_404(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post("/api/tokens/999/revoke", expect_status=404)