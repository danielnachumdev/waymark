from fastapi.testclient import TestClient

from tests.helpers import bearer, link_as_collaborator, mint_api_token
from waymark.db import database
from waymark.main import create_app
from waymark.models import User
from waymark.security import password_hasher


def _bootstrap(client: TestClient) -> dict:
    res = client.post(
        "/api/auth/bootstrap",
        json={
            "email": "ops@example.com",
            "display_name": "Ops",
            "password": "password1234",
        },
    )
    assert res.status_code == 200
    return res.json()


def _create_user(email: str, display_name: str, password: str) -> User:
    session = database.session()
    try:
        user = User(
            email=email,
            display_name=display_name,
            password_hash=password_hasher.hash(password),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        session.expunge(user)
        return user
    finally:
        session.close()


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def test_creator_auto_watches_new_task_and_can_unwatch() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    created = client.post("/api/tasks", json={"title": "Auto watch me"})
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]

    detail = client.get(f"/api/tasks/{task_id}")
    assert detail.status_code == 200
    assert detail.json()["watching"] is True
    assert client.get(f"/api/tasks/{task_id}/watch").json() == {"watching": True}

    assert client.delete(f"/api/tasks/{task_id}/watch").status_code == 204
    assert client.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}
    assert client.get(f"/api/tasks/{task_id}").json()["watching"] is False

    assert client.put(f"/api/tasks/{task_id}/watch").status_code == 200
    assert client.get(f"/api/tasks/{task_id}/watch").json() == {"watching": True}

    sub = client.post(
        "/api/tasks",
        json={"title": "Child", "parent_task_id": task_id},
    )
    assert sub.status_code == 201, sub.text
    assert client.get(f"/api/tasks/{sub.json()['id']}/watch").json() == {
        "watching": True
    }

    first_ext = client.post(
        "/api/tasks",
        json={"title": "External", "external_id": "ext-auto-watch-1"},
    )
    assert first_ext.status_code == 201, first_ext.text
    ext_id = first_ext.json()["id"]
    assert client.get(f"/api/tasks/{ext_id}/watch").json() == {"watching": True}
    assert client.delete(f"/api/tasks/{ext_id}/watch").status_code == 204
    idempotent = client.post(
        "/api/tasks",
        json={"title": "ignored", "external_id": "ext-auto-watch-1"},
    )
    assert idempotent.status_code == 200, idempotent.text
    assert idempotent.json()["id"] == ext_id
    assert client.get(f"/api/tasks/{ext_id}/watch").json() == {"watching": False}

    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    share = client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "editor"},
    )
    assert share.status_code == 201
    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    raw, _ = mint_api_token(user_id=owner["id"], name="demo-api")
    agent_task = client.post(
        "/api/tasks",
        headers=bearer(raw),
        json={"title": "Agent created"},
    )
    assert agent_task.status_code == 201, agent_task.text
    agent_id = agent_task.json()["id"]
    assert client.get(f"/api/tasks/{agent_id}/watch").json() == {"watching": True}


def test_watch_status_change_creates_notification() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Watched board"}).json()["id"]

    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    share = client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "editor"},
    )
    assert share.status_code == 201

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200

    watch = client.put(f"/api/tasks/{task_id}/watch")
    assert watch.status_code == 200
    assert watch.json() == {"watching": True}

    detail = client.get(f"/api/tasks/{task_id}")
    assert detail.status_code == 200
    assert detail.json()["watching"] is True

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    status_res = client.post(
        f"/api/tasks/{task_id}/status", json={"status": "in_progress"}
    )
    assert status_res.status_code == 200

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")

    count = client.get("/api/notifications/unread-count")
    assert count.status_code == 200
    assert count.json()["count"] == 1

    feed = client.get("/api/notifications?unread_only=true")
    assert feed.status_code == 200
    assert len(feed.json()) == 1
    note = feed.json()[0]
    assert note["kind"] == "status_changed"
    assert note["task_id"] == task_id
    assert note["user_id"] == alex.id
    assert note["read_at"] is None

    marked = client.post(f"/api/notifications/{note['id']}/read")
    assert marked.status_code == 200
    assert marked.json()["read_at"] is not None
    assert client.get("/api/notifications/unread-count").json()["count"] == 0


def test_comment_mentions_and_watchers() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Mention me"}).json()["id"]

    alex = _create_user("alex@example.com", "Alex", "password123")
    blair = _create_user("blair@example.com", "Blair", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    link_as_collaborator(owner_user_id=owner["id"], contact=blair)
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "editor"},
    )
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "blair@example.com", "role": "viewer"},
    )

    client.post("/api/auth/logout")
    _login(client, "blair@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.put(f"/api/tasks/{task_id}/watch").status_code == 200

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    commented = client.post(
        f"/api/tasks/{task_id}/comments",
        json={"body": "Please review @alex@example.com — thanks"},
    )
    assert commented.status_code == 201
    body = commented.json()
    assert body["mentioned_user_ids"] == [alex.id]
    assert "body" in body

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    alex_feed = client.get("/api/notifications?unread_only=true").json()
    assert len(alex_feed) == 1
    assert alex_feed[0]["kind"] == "mentioned"

    client.post("/api/auth/logout")
    _login(client, "blair@example.com", "password123")
    blair_feed = client.get("/api/notifications?unread_only=true").json()
    assert len(blair_feed) == 1
    assert blair_feed[0]["kind"] == "commented"

    detail = client.get(f"/api/tasks/{task_id}").json()
    comment_events = [e for e in detail["events"] if e["type"] == "commented"]
    assert len(comment_events) == 1


def test_unwatch_stops_notifications_and_actor_skipped() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Quiet"}).json()["id"]
    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "editor"},
    )

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200
    client.put(f"/api/tasks/{task_id}/watch")
    client.delete(f"/api/tasks/{task_id}/watch")
    assert client.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    client.put(f"/api/tasks/{task_id}/watch")
    client.post(f"/api/tasks/{task_id}/status", json={"status": "done"})

    assert client.get("/api/notifications/unread-count").json()["count"] == 0

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.get("/api/notifications/unread-count").json()["count"] == 0


def test_mark_all_read() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Batch"}).json()["id"]
    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "viewer"},
    )

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200
    client.put(f"/api/tasks/{task_id}/watch")

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    client.post(f"/api/tasks/{task_id}/status", json={"status": "blocked"})
    client.post(f"/api/tasks/{task_id}/status", json={"status": "backlog"})

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.get("/api/notifications/unread-count").json()["count"] == 2
    cleared = client.post("/api/notifications/read-all")
    assert cleared.status_code == 200
    assert cleared.json()["count"] == 0
    assert client.get("/api/notifications/unread-count").json()["count"] == 0


def test_list_filter_sort_and_filtered_read_all() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Filter feed"}).json()["id"]
    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "editor"},
    )

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.put(f"/api/tasks/{task_id}/watch").status_code == 200

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    assert (
        client.post(
            f"/api/tasks/{task_id}/status", json={"status": "in_progress"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/tasks/{task_id}", json={"priority": 1, "title": "Filter feed v2"}
        ).status_code
        == 200
    )
    artifact = client.post(
        f"/api/tasks/{task_id}/artifacts",
        json={"kind": "text", "title": "notes.txt", "content_text": "hello"},
    )
    assert artifact.status_code == 201, artifact.text

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")

    all_feed = client.get("/api/notifications").json()
    kinds = {row["kind"] for row in all_feed}
    assert "status_changed" in kinds
    assert "task_updated" in kinds
    assert "artifact_added" in kinds

    filtered = client.get(
        "/api/notifications",
        params=[("kind", "status_changed"), ("kind", "artifact_added"), ("sort", "oldest")],
    )
    assert filtered.status_code == 200
    rows = filtered.json()
    assert [row["kind"] for row in rows] == ["status_changed", "artifact_added"]

    newest = client.get(
        "/api/notifications",
        params=[("kind", "status_changed"), ("kind", "artifact_added"), ("sort", "newest")],
    ).json()
    assert [row["kind"] for row in newest] == ["artifact_added", "status_changed"]

    count = client.get(
        "/api/notifications/unread-count",
        params=[("kind", "status_changed")],
    )
    assert count.json()["count"] == 1

    cleared = client.post(
        "/api/notifications/read-all",
        params=[("kind", "status_changed")],
    )
    assert cleared.status_code == 200
    assert cleared.json()["count"] == 0
    assert (
        client.get(
            "/api/notifications/unread-count",
            params=[("kind", "status_changed")],
        ).json()["count"]
        == 0
    )
    assert (
        client.get(
            "/api/notifications/unread-count",
            params=[("kind", "artifact_added")],
        ).json()["count"]
        == 1
    )

    # Explicit empty kind list matches nothing (vs omitting kind = all).
    empty = client.get("/api/notifications", params=[("kind", "")])
    assert empty.status_code == 200
    # Unknown / blank kinds are ignored; if only blanks remain → empty match.
    assert empty.json() == []


def test_task_update_and_claim_notifications() -> None:
    client = TestClient(create_app())
    owner = _bootstrap(client)
    task_id = client.post("/api/tasks", json={"title": "Lease watch"}).json()["id"]
    alex = _create_user("alex@example.com", "Alex", "password123")
    link_as_collaborator(owner_user_id=owner["id"], contact=alex)
    client.post(
        f"/api/tasks/{task_id}/shares",
        json={"email": "alex@example.com", "role": "viewer"},
    )

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.put(f"/api/tasks/{task_id}/watch").status_code == 200

    client.post("/api/auth/logout")
    _login(client, "ops@example.com", "password1234")
    raw, _ = mint_api_token(user_id=owner["id"], name="demo-api")
    claim = client.post(
        f"/api/tasks/{task_id}/claim",
        headers=bearer(raw),
        json={"lease_seconds": 60},
    )
    assert claim.status_code == 200, claim.text
    release = client.post(
        f"/api/tasks/{task_id}/release",
        headers=bearer(raw),
    )
    assert release.status_code == 200, release.text

    client.post("/api/auth/logout")
    _login(client, "alex@example.com", "password123")
    feed = client.get("/api/notifications?unread_only=true").json()
    kinds = [row["kind"] for row in feed]
    assert "claimed" in kinds
    assert "released" in kinds
