from datetime import UTC, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.helpers import bootstrap_owner
from waymark.db import UTCDateTime, database
from waymark.main import create_app
from waymark.models import Task


def _load_task(public_id: str) -> Task:
    db = database.SessionLocal()
    try:
        task = db.scalar(select(Task).where(Task.public_id == public_id))
        assert task is not None
        return task
    finally:
        db.close()


def test_normalize_treats_naive_as_utc_and_converts_offsets() -> None:
    naive = datetime(2026, 12, 20, 10, 0)
    plus_two = datetime(2026, 12, 20, 10, 0, tzinfo=timezone(timedelta(hours=2)))
    assert UTCDateTime.normalize(naive) == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    assert UTCDateTime.normalize(plus_two) == datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
    assert UTCDateTime.normalize(plus_two).tzinfo is UTC


def test_orm_reads_come_back_aware_utc() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={"title": "Aware", "due_at": "2026-12-20T10:00:00Z"},
    )
    assert created.status_code == 201, created.text
    task = _load_task(created.json()["id"])
    assert task.created_at.tzinfo is UTC
    assert task.due_at == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def test_offset_input_is_stored_as_the_same_instant() -> None:
    client = TestClient(create_app())
    bootstrap_owner(client)
    created = client.post(
        "/api/tasks",
        json={"title": "Offset", "due_at": "2026-12-20T10:00:00+02:00"},
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    assert _load_task(task_id).due_at == datetime(2026, 12, 20, 8, 0, tzinfo=UTC)

    detail = client.get(f"/api/tasks/{task_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["task"]["due_at"] == "2026-12-20T08:00:00Z"
