from tests.unit.base import ApiTestCase


def _subscription_body(endpoint: str = "https://push.example.com/sub/abc") -> dict:
    return {
        "endpoint": endpoint,
        "keys": {
            "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlGSi21A",
            "auth": "tBHItJI5svbpez7KI4CCXg",
        },
        "user_agent": "pytest",
    }


class TestPushSubscriptions(ApiTestCase):
    def test_push_requires_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/me/push/vapid-public-key", expect_status=401)
        self.http.get("/api/me/push/subscriptions", expect_status=401)
        self.http.post(
            "/api/me/push/subscriptions",
            json=_subscription_body(),
            expect_status=401,
        )

    def test_vapid_public_key_and_subscription_crud(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        vapid = self.http.get("/api/me/push/vapid-public-key").json()
        assert isinstance(vapid["public_key"], str)
        assert len(vapid["public_key"]) > 20

        body = self.http.post(
            "/api/me/push/subscriptions",
            json=_subscription_body(),
            expect_status=201,
        ).json()
        assert body["endpoint"].startswith("https://")
        sub_id = body["id"]

        listed = self.http.get("/api/me/push/subscriptions").json()
        assert len(listed) == 1
        assert listed[0]["id"] == sub_id

        again = self.http.post(
            "/api/me/push/subscriptions",
            json=_subscription_body(),
            expect_status=201,
        ).json()
        assert again["id"] == sub_id

        self.http.delete(f"/api/me/push/subscriptions/{sub_id}", expect_status=204)
        assert self.http.get("/api/me/push/subscriptions").json() == []

    def test_push_subscription_rejects_non_https(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post(
            "/api/me/push/subscriptions",
            json=_subscription_body(endpoint="http://insecure.example/sub"),
            expect_status=422,
        )

    def test_push_notification_kinds_preference(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        assert self.http.patch(
            "/api/me/preferences",
            json={"push_notification_kinds": ["mentioned", "claimed"]},
        ).json()["push_notification_kinds"] == ["mentioned", "claimed"]

        self.http.patch(
            "/api/me/preferences",
            json={"push_notification_kinds": ["not_a_kind"]},
            expect_status=422,
        )