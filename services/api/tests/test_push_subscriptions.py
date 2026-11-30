from fastapi.testclient import TestClient

from tests.helpers import bootstrap_owner
from waymark.main import create_app


def _subscription_body(endpoint: str = "https://push.example.com/sub/abc") -> dict:
    return {
        "endpoint": endpoint,
        "keys": {
            "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlGSi21A",
            "auth": "tBHItJI5svbpez7KI4CCXg",
        },
        "user_agent": "pytest",
    }


def test_push_requires_auth() -> None:
    client = TestClient(create_app())
    assert client.get("/api/me/push/vapid-public-key").status_code == 401
    assert client.get("/api/me/push/subscriptions").status_code == 401
    assert (
        client.post("/api/me/push/subscriptions", json=_subscription_body()).status_code
        == 401
    )


def test_vapid_public_key_and_subscription_crud() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)

    vapid = client.get("/api/me/push/vapid-public-key")
    assert vapid.status_code == 200
    assert isinstance(vapid.json()["public_key"], str)
    assert len(vapid.json()["public_key"]) > 20

    created = client.post("/api/me/push/subscriptions", json=_subscription_body())
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["endpoint"].startswith("https://")
    sub_id = body["id"]

    listed = client.get("/api/me/push/subscriptions")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == sub_id

    again = client.post("/api/me/push/subscriptions", json=_subscription_body())
    assert again.status_code == 201
    assert again.json()["id"] == sub_id

    deleted = client.delete(f"/api/me/push/subscriptions/{sub_id}")
    assert deleted.status_code == 204
    assert client.get("/api/me/push/subscriptions").json() == []


def test_push_subscription_rejects_non_https() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    bad = client.post(
        "/api/me/push/subscriptions",
        json=_subscription_body(endpoint="http://insecure.example/sub"),
    )
    assert bad.status_code == 422


def test_push_notification_kinds_preference() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)

    patched = client.patch(
        "/api/me/preferences",
        json={"push_notification_kinds": ["mentioned", "claimed"]},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["push_notification_kinds"] == ["mentioned", "claimed"]

    bad = client.patch(
        "/api/me/preferences",
        json={"push_notification_kinds": ["not_a_kind"]},
    )
    assert bad.status_code == 422
