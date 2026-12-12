"""Recurring tasks: advance-in-place on done."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.helpers import bootstrap_owner
from waymark.main import create_app


def _due(days: int = 0) -> str:
    when = datetime.now(UTC).replace(hour=17, minute=0, second=0, microsecond=0)
    when = when + timedelta(days=days)
    return when.isoformat().replace("+00:00", "Z")


def test_create_requires_due_for_recurrence() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    res = client.post(
        "/api/tasks",
        json={
            "title": "No due",
            "recurrence": {"freq": "daily", "interval": 1, "mode": "schedule"},
        },
    )
    assert res.status_code == 422


def test_complete_advances_daily_schedule() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    due = _due(0)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Daily standup",
            "due_at": due,
            "recurrence": {
                "freq": "daily",
                "interval": 1,
                "mode": "schedule",
                "ends": {"type": "never"},
            },
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["recurrence"]["freq"] == "daily"
    assert task["recurrence_summary"]
    task_id = task["id"]
    prev_due = task["due_at"]

    done = client.post(f"/api/tasks/{task_id}/status", json={"status": "done"})
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "backlog"
    assert body["completed_at"] is None
    assert body["due_at"] != prev_due
    assert body["recurrence"]["occurrences_done"] == 1


def test_count_ends_as_terminal_done() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Twice only",
            "due_at": _due(0),
            "recurrence": {
                "freq": "daily",
                "interval": 1,
                "mode": "schedule",
                "ends": {"type": "count", "count": 1},
            },
        },
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    done = client.post(f"/api/tasks/{task_id}/status", json={"status": "done"})
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "done"
    assert body["completed_at"] is not None
    assert body["recurrence"]["occurrences_done"] == 1


def test_cancel_does_not_advance() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Cancel me",
            "due_at": _due(0),
            "recurrence": {"freq": "weekly", "mode": "schedule"},
        },
    )
    task_id = created.json()["id"]
    prev = created.json()["due_at"]
    cancelled = client.post(
        f"/api/tasks/{task_id}/status", json={"status": "cancelled"}
    )
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["due_at"] == prev
    assert body["recurrence"]["occurrences_done"] == 0


def test_clear_recurrence_and_patch() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Patch rec",
            "due_at": _due(1),
            "recurrence": {"freq": "daily", "mode": "schedule"},
        },
    )
    task_id = created.json()["id"]
    patched = client.patch(
        f"/api/tasks/{task_id}",
        json={
            "recurrence": {
                "freq": "weekly",
                "by_weekday": ["MO", "FR"],
                "mode": "completion",
                "ends": {"type": "never"},
            }
        },
    )
    assert patched.status_code == 200
    assert patched.json()["recurrence"]["freq"] == "weekly"
    assert patched.json()["recurrence"]["mode"] == "completion"

    cleared = client.patch(
        f"/api/tasks/{task_id}", json={"clear_recurrence": True}
    )
    assert cleared.status_code == 200
    assert cleared.json()["recurrence"] is None


def test_clear_due_clears_recurrence() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={
            "title": "Clear due",
            "due_at": _due(0),
            "recurrence": {"freq": "daily", "mode": "schedule"},
        },
    )
    task_id = created.json()["id"]
    cleared = client.patch(
        f"/api/tasks/{task_id}", json={"clear_due_at": True}
    )
    assert cleared.status_code == 200
    assert cleared.json()["due_at"] is None
    assert cleared.json()["recurrence"] is None
