"""Due reminders: API + ICS VALARM."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.helpers import bootstrap_owner
from waymark.main import create_app
from waymark.reminders import ReminderOffset
from waymark.schemas.reminders import TaskReminder


def _due(days: int = 30) -> str:
    when = datetime.now(UTC).replace(hour=17, minute=0, second=0, microsecond=0)
    return (when + timedelta(days=days)).isoformat().replace("+00:00", "Z")


def test_reminders_require_due() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    res = client.post(
        "/api/tasks",
        json={
            "title": "No due",
            "reminders": [{"amount": 1, "unit": "weeks"}],
        },
    )
    assert res.status_code == 422


def test_set_and_clear_reminders() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Plan ahead",
            "due_at": _due(60),
            "reminders": [
                {"amount": 1, "unit": "months"},
                {"amount": 2, "unit": "weeks"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert len(body["reminders"]) == 2
    assert body["reminders_summary"]
    assert "month" in body["reminders_summary"].lower()
    task_id = body["id"]

    cleared = client.patch(
        f"/api/tasks/{task_id}", json={"clear_reminders": True}
    )
    assert cleared.status_code == 200
    assert cleared.json()["reminders"] == []
    assert cleared.json()["reminders_summary"] is None


def test_clear_due_clears_reminders() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Clear due",
            "due_at": _due(10),
            "reminders": [{"amount": 1, "unit": "days"}],
        },
    )
    task_id = created.json()["id"]
    cleared = client.patch(f"/api/tasks/{task_id}", json={"clear_due_at": True})
    assert cleared.status_code == 200
    assert cleared.json()["due_at"] is None
    assert cleared.json()["reminders"] == []


def test_ics_includes_valarm() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    due = _due(40)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Calendar remind me",
            "due_at": due,
            "reminders": [
                {"amount": 2, "unit": "weeks"},
                {"amount": 1, "unit": "days"},
            ],
        },
    )
    assert created.status_code == 201
    feed = client.post(
        "/api/me/calendar-feeds",
        json={"name": "calendar", "redacted": False},
    )
    assert feed.status_code == 201
    token = feed.json()["token"]
    guest = TestClient(create_app())
    ics = guest.get(f"/api/public/calendar/{token}.ics")
    assert ics.status_code == 200
    text = ics.text
    assert "BEGIN:VALARM" in text
    assert "TRIGGER:-P14D" in text or "TRIGGER:-P2W" in text
    assert "ACTION:DISPLAY" in text
    assert text.count("BEGIN:VALARM") >= 2


def test_month_offset_math() -> None:
    offset = ReminderOffset()
    due = datetime(2026, 6, 15, 17, 0, tzinfo=UTC)
    trig = offset.trigger_at(due, TaskReminder(amount=1, unit="months"))
    assert trig.date().isoformat() == "2026-05-15"
