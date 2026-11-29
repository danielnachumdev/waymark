from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.helpers import bootstrap_owner, invite_and_register_contact
from waymark.main import create_app


def _login(client: TestClient, email: str, password: str = "password1234") -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def _create_feed(
    client: TestClient,
    *,
    name: str = "calendar",
    redacted: bool = False,
    expires_at: str | None = None,
) -> dict:
    body: dict = {"name": name, "redacted": redacted}
    if expires_at is not None:
        body["expires_at"] = expires_at
    res = client.post("/api/me/calendar-feeds", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def test_multi_feeds_full_redacted_rename_revoke_and_public_ics() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    listed = client.get("/api/me/calendar-feeds")
    assert listed.status_code == 200
    assert listed.json() == []

    due = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    owned = client.post(
        "/api/tasks",
        json={
            "title": "Owner due",
            "priority": 2,
            "due_at": due,
            "description": "Secret note with person@example.com",
        },
    )
    assert owned.status_code == 201, owned.text
    owned_id = owned.json()["id"]
    assert (
        client.post("/api/tasks", json={"title": "No due", "priority": 2}).status_code
        == 201
    )
    done = client.post(
        "/api/tasks",
        json={"title": "Done due", "priority": 2, "due_at": due},
    )
    assert done.status_code == 201
    assert (
        client.post(
            f"/api/tasks/{done.json()['id']}/status",
            json={"status": "done"},
        ).status_code
        == 200
    )

    full = _create_feed(client, name="work")
    redacted = _create_feed(client, name="busy", redacted=True)
    assert full["token"].startswith("wcf_")
    assert redacted["token"].startswith("wcf_")
    assert full["redacted"] is False
    assert redacted["redacted"] is True
    assert full["expires_at"] is None
    assert "token" not in client.get("/api/me/calendar-feeds").json()[0]

    feeds = client.get("/api/me/calendar-feeds").json()
    assert len(feeds) == 2
    assert {f["name"] for f in feeds} == {"work", "busy"}

    renamed = client.patch(
        f"/api/me/calendar-feeds/{full['id']}",
        json={"name": "office"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "office"
    assert renamed.json()["redacted"] is False

    guest = TestClient(create_app())
    ics = guest.get(f"/api/public/calendar/{full['token']}.ics")
    assert ics.status_code == 200, ics.text
    assert "text/calendar" in ics.headers["content-type"]
    body = ics.text
    assert "BEGIN:VCALENDAR" in body
    assert "SUMMARY:Owner due" in body
    assert f"UID:{owned_id}@waymark" in body
    assert f"/tasks/{owned_id}" in body
    assert "Secret note with person@example.com" in body
    assert "SUMMARY:No due" not in body
    assert "SUMMARY:Done due" not in body

    red_body = guest.get(f"/api/public/calendar/{redacted['token']}.ics").text
    assert "SUMMARY:Waymark task" in red_body
    assert "SUMMARY:Owner due" not in red_body
    assert "person@example.com" not in red_body
    assert f"/tasks/{owned_id}" not in red_body

    assert (
        guest.get(f"/api/public/calendar/{full['token']}/redacted.ics").status_code
        == 404
    )

    revoked = client.post(f"/api/me/calendar-feeds/{full['id']}/revoke")
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    remaining = client.get("/api/me/calendar-feeds").json()
    assert len(remaining) == 1
    assert remaining[0]["name"] == "busy"
    assert guest.get(f"/api/public/calendar/{full['token']}.ics").status_code == 404
    assert guest.get(f"/api/public/calendar/{redacted['token']}.ics").status_code == 200
    assert guest.get("/api/public/calendar/wcf_not-real.ics").status_code == 404


def test_expired_feed_returns_404() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    feed = _create_feed(client, name="old", expires_at=past)
    guest = TestClient(create_app())
    assert guest.get(f"/api/public/calendar/{feed['token']}.ics").status_code == 404


def test_shared_task_prefixed_in_sharee_feed() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    due = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    shared = client.post(
        "/api/tasks",
        json={"title": "Team deadline", "priority": 2, "due_at": due},
    )
    assert shared.status_code == 201
    shared_id = shared.json()["id"]
    invite_and_register_contact(
        client, email="alex@example.com", display_name="Alex"
    )
    assert (
        client.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
        ).status_code
        == 201
    )

    _login(client, "alex@example.com")
    mine = client.post(
        "/api/tasks",
        json={"title": "Alex own", "priority": 2, "due_at": due},
    )
    assert mine.status_code == 201
    full = _create_feed(client, name="calendar")
    redacted = _create_feed(client, name="busy", redacted=True)

    guest = TestClient(create_app())
    body = guest.get(f"/api/public/calendar/{full['token']}.ics").text
    assert "SUMMARY:Alex own" in body
    assert "SUMMARY:[Shared] Team deadline" in body
    red = guest.get(f"/api/public/calendar/{redacted['token']}.ics").text
    assert "SUMMARY:Alex own" not in red
    assert "Team deadline" not in red
    assert "SUMMARY:Waymark task" in red
    assert "SUMMARY:[Shared] Waymark task" in red
