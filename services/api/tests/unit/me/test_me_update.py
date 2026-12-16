from tests.unit.base import ApiTestCase


class TestMeUpdate(ApiTestCase):
    def test_patch_me_requires_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.patch("/api/auth/me", json={"display_name": "Ops"}, expect_status=401)

    def test_patch_me_updates_display_name(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        me = self.http.get("/api/auth/me").json()
        assert me["display_name"] == "Ops"
        assert me["email"] == self.default_email

        patched = self.http.patch(
            "/api/auth/me", json={"display_name": "Ops Lead"}
        ).json()
        assert patched["display_name"] == "Ops Lead"
        assert patched["email"] == self.default_email

        assert self.http.get("/api/auth/me").json()["display_name"] == "Ops Lead"
        assert self.http.get("/api/auth/status").json()["user"]["display_name"] == (
            "Ops Lead"
        )

    def test_patch_me_rejects_empty_name(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        self.http.patch("/api/auth/me", json={"display_name": ""}, expect_status=422)
        self.http.patch("/api/auth/me", json={"display_name": "   "}, expect_status=422)

    def test_patch_me_rejects_email_change(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        self.http.patch(
            "/api/auth/me",
            json={"display_name": "Ops", "email": "other@example.com"},
            expect_status=422,
        )
        assert self.http.get("/api/auth/me").json()["email"] == self.default_email

    def test_patch_me_via_api_token(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _token_id = self.mint_api_token(user_id=user["id"])

        res = self.http.patch(
            "/api/auth/me",
            headers=self.bearer(raw),
            json={"display_name": "Token Ops"},
        ).json()
        assert res["display_name"] == "Token Ops"