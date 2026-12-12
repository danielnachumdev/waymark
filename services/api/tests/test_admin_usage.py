import json
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.helpers import bearer, bootstrap_owner, mint_api_token
from tests.test_admin_access import MEMBER_PASSWORD, _create_member_user, _login
from waymark.api.admin.admin_path_anonymizer import AdminPathAnonymizer
from waymark.db import database
from waymark.main import create_app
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


def _expire_claim(public_id: str) -> None:
    db = database.SessionLocal()
    try:
        task = db.scalar(select(Task).where(Task.public_id == public_id))
        assert task is not None
        task.claim_expires_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()


def test_admin_usage_counts_active_and_expired_claims() -> None:
    client = TestClient(create_app())
    owner = bootstrap_owner(client)
    raw, _ = mint_api_token(user_id=owner["id"])
    task_ids = []
    for title in ("Active claim", "Stale claim"):
        created = client.post("/api/tasks", json={"title": title})
        assert created.status_code == 201, created.text
        task_ids.append(created.json()["id"])
    for task_id in task_ids:
        claim = client.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 600},
            headers=bearer(raw),
        )
        assert claim.status_code == 200, claim.text
    _expire_claim(task_ids[1])

    usage = client.get("/api/admin/usage?window_days=7")
    assert usage.status_code == 200, usage.text
    body = usage.json()
    assert body["claims_active"] == 1
    assert body["claims_expired"] == 1


def test_path_anonymizer_strips_ids() -> None:
    anonymizer = AdminPathAnonymizer()
    assert (
        anonymizer.anonymize("/api/tasks/AbCdEfGhIjKl/comments/42")
        == "/api/tasks/:id/comments/:id"
    )
    assert anonymizer.anonymize("/api/health") == "/api/health"
