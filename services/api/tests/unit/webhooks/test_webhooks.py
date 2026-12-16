import hashlib
import hmac
import json

from tests.unit.base import ApiTestCase
from waymark.webhooks.webhook_http_gateway import WebhookHttpResult


class _FakeHttp:
    def __init__(self, *, status_code: int = 200, raise_exc: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self._status_code = status_code
        self._raise_exc = raise_exc

    def post(self, url: str, *, content: bytes, headers: dict[str, str]) -> WebhookHttpResult:
        self.calls.append({"url": url, "content": content, "headers": headers})
        if self._raise_exc is not None:
            raise self._raise_exc
        return WebhookHttpResult(status_code=self._status_code, text="ok")


def _install_fake(monkeypatch, fake: _FakeHttp) -> None:
    monkeypatch.setattr(
        "waymark.webhooks.webhook_delivery_service.WebhookHttpGateway",
        lambda *args, **kwargs: fake,
    )


def _assert_signed_delivery(
    call: dict,
    *,
    secret: str,
    event_type: str,
    task_id: str,
    data_subset: dict | None = None,
) -> None:
    body = call["content"]
    headers = call["headers"]
    assert headers["X-Waymark-Event"] == event_type
    assert headers["Content-Type"] == "application/json"
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert headers["X-Waymark-Signature"] == expected
    payload = json.loads(body)
    assert payload["type"] == event_type
    assert payload["task"]["id"] == task_id
    assert "event_id" in payload
    assert "actor" in payload
    if data_subset:
        for key, value in data_subset.items():
            assert payload["data"][key] == value


class TestWebhooks(ApiTestCase):
    def _create_webhook(
        self,
        *,
        name: str = "Slack bridge",
        url: str = "https://hooks.example.com/waymark",
        event_types: list[str] | None = None,
    ) -> dict:
        body: dict = {"name": name, "url": url}
        if event_types is not None:
            body["event_types"] = event_types
        return self.http.post("/api/webhooks", json=body, expect_status=201).json()

    def test_webhook_crud_and_secret_once(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        created = self._create_webhook(event_types=["status_changed", "commented"])
        assert created["secret"].startswith("whsec_")
        assert set(created["event_types"]) == {"status_changed", "commented"}
        assert created["enabled"] is True
        secret = created["secret"]
        wid = created["id"]

        rows = self.http.get("/api/webhooks").json()
        assert len(rows) == 1
        assert "secret" not in rows[0]
        assert rows[0]["id"] == wid

        updated = self.http.patch(
            f"/api/webhooks/{wid}",
            json={"enabled": False, "name": "Paused Slack"},
        ).json()
        assert updated["enabled"] is False
        assert updated["name"] == "Paused Slack"

        self.http.delete(f"/api/webhooks/{wid}", expect_status=204)
        assert self.http.get("/api/webhooks").json() == []
        assert secret

    def test_agent_token_cannot_manage_webhooks(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        raw, _ = self.mint_api_token(user_id=owner["id"], name="demo-api")
        self.client.cookies.clear()
        self.http.get("/api/webhooks", headers=self.bearer(raw), expect_status=403)

    def test_status_claim_comment_fire_signed_webhooks(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        fake = _FakeHttp()
        _install_fake(monkeypatch, fake)

        hook = self._create_webhook()
        secret = hook["secret"]

        task = self.http.post(
            "/api/tasks", json={"title": "Bridge demo"}, expect_status=201
        ).json()
        task_id = task["id"]

        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "done"})
        assert len(fake.calls) == 1
        _assert_signed_delivery(
            fake.calls[0],
            secret=secret,
            event_type="status_changed",
            task_id=task_id,
            data_subset={"to": "done"},
        )

        raw, token_id = self.mint_api_token(user_id=owner["id"], name="demo-api")
        self.http.post(
            f"/api/tasks/{task_id}/claim",
            headers=self.bearer(raw),
            json={"lease_seconds": 60},
        )
        assert len(fake.calls) == 2
        _assert_signed_delivery(
            fake.calls[1],
            secret=secret,
            event_type="claimed",
            task_id=task_id,
            data_subset={"claimed_by_token_id": token_id},
        )

        comment = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Shipped to WhatsApp bridge"},
            expect_status=201,
        ).json()
        assert comment["body"] == "Shipped to WhatsApp bridge"
        assert len(fake.calls) == 3
        _assert_signed_delivery(
            fake.calls[2],
            secret=secret,
            event_type="commented",
            task_id=task_id,
            data_subset={"body": "Shipped to WhatsApp bridge"},
        )

        self.http.post(f"/api/tasks/{task_id}/release", headers=self.bearer(raw))
        assert len(fake.calls) == 4
        _assert_signed_delivery(
            fake.calls[3],
            secret=secret,
            event_type="released",
            task_id=task_id,
        )

        hooks = self.http.get("/api/webhooks").json()
        assert hooks[0]["last_status_code"] == 200
        assert hooks[0]["last_error"] is None
        assert hooks[0]["last_delivered_at"] is not None

    def test_webhook_delivery_errors_fail_soft(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        fake = _FakeHttp(raise_exc=RuntimeError("connection refused"))
        _install_fake(monkeypatch, fake)
        self._create_webhook(event_types=["status_changed"])
        task = self.http.post(
            "/api/tasks", json={"title": "Soft fail"}, expect_status=201
        ).json()

        res = self.http.post(
            f"/api/tasks/{task['id']}/status", json={"status": "in_progress"}
        ).json()
        assert res["status"] == "in_progress"
        assert len(fake.calls) == 1

        hooks = self.http.get("/api/webhooks").json()
        assert hooks[0]["last_error"] is not None
        assert "connection refused" in hooks[0]["last_error"]

    def test_share_and_unshare_fire_webhooks(self, tmp_path, monkeypatch) -> None:
        from waymark.models import User
        from waymark.security import password_hasher

        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        fake = _FakeHttp()
        _install_fake(monkeypatch, fake)
        hook = self._create_webhook(event_types=["shared", "unshared"])
        secret = hook["secret"]

        db = self.open_db()
        try:
            user = User(
                email="alex@example.com",
                display_name="Alex",
                password_hash=password_hasher.hash("password123"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            db.expunge(user)
            sharee_id = user.id
            sharee = user
        finally:
            db.close()
        self.link_as_collaborator(owner_user_id=owner["id"], contact=sharee)

        task_id = self.http.post(
            "/api/tasks", json={"title": "Share bridge"}, expect_status=201
        ).json()["id"]
        membership_id = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        ).json()["id"]
        assert len(fake.calls) == 1
        _assert_signed_delivery(
            fake.calls[0],
            secret=secret,
            event_type="shared",
            task_id=task_id,
            data_subset={
                "user_id": sharee_id,
                "email": "alex@example.com",
                "role": "editor",
                "membership_id": membership_id,
            },
        )

        self.http.delete(
            f"/api/tasks/{task_id}/shares/{membership_id}", expect_status=204
        )
        assert len(fake.calls) == 2
        _assert_signed_delivery(
            fake.calls[1],
            secret=secret,
            event_type="unshared",
            task_id=task_id,
            data_subset={
                "user_id": sharee_id,
                "email": "alex@example.com",
                "role": "editor",
                "membership_id": membership_id,
            },
        )

    def test_event_type_filter_skips_unsubscribed(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        fake = _FakeHttp()
        _install_fake(monkeypatch, fake)
        self._create_webhook(event_types=["commented"])
        task = self.http.post(
            "/api/tasks", json={"title": "Filtered"}, expect_status=201
        ).json()
        self.http.post(f"/api/tasks/{task['id']}/status", json={"status": "done"})
        assert fake.calls == []
        self.http.post(
            f"/api/tasks/{task['id']}/comments",
            json={"body": "hi"},
            expect_status=201,
        )
        assert len(fake.calls) == 1