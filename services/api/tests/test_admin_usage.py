import json

from fastapi.testclient import TestClient

from tests.helpers import bootstrap_owner
from tests.test_admin_access import MEMBER_PASSWORD, _create_member_user, _login
from waymark.api.admin.admin_path_anonymizer import AdminPathAnonymizer
from waymark.main import create_app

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


def test_admin_usage_requires_users_admin() -> None:
    client = TestClient(create_app())
    assert client.get("/api/admin/usage").status_code == 401
    bootstrap_owner(client)
    assert client.get("/api/admin/usage").status_code == 200
    client.post("/api/auth/logout")
    _create_member_user()
    _login(client, "alex@example.com", MEMBER_PASSWORD)
    assert client.get("/api/admin/usage").status_code == 403


def test_admin_usage_is_aggregate_and_omits_identity() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post("/api/tasks", json={"title": "Secret launch plan"})
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    comment = client.post(
        f"/api/tasks/{task_id}/comments",
        json={"body": "internal note"},
    )
    assert comment.status_code == 201, comment.text

    usage = client.get("/api/admin/usage?window_days=7")
    assert usage.status_code == 200, usage.text
    body = usage.json()
    assert body["users_count"] >= 1
    assert body["tasks_total"] >= 1
    assert body["comments_in_window"] >= 1
    assert body["events_in_window"] >= 1
    dumped = json.dumps(body)
    assert "ops@example.com" not in dumped
    assert "Secret launch plan" not in dumped
    assert "Ops" not in dumped
    leaked = FORBIDDEN_KEYS.intersection(_walk_keys(body))
    assert not leaked, leaked


def test_path_anonymizer_strips_ids() -> None:
    anonymizer = AdminPathAnonymizer()
    assert (
        anonymizer.anonymize("/api/tasks/AbCdEfGhIjKl/comments/42")
        == "/api/tasks/:id/comments/:id"
    )
    assert anonymizer.anonymize("/api/health") == "/api/health"
