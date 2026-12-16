from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.db import UTCDateTime
from waymark.models import Task


def test_normalize_treats_naive_as_utc_and_converts_offsets() -> None:
    naive = datetime(2026, 12, 20, 10, 0)
    plus_two = datetime(2026, 12, 20, 10, 0, tzinfo=timezone(timedelta(hours=2)))
    assert UTCDateTime.normalize(naive) == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    assert UTCDateTime.normalize(plus_two) == datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
    assert UTCDateTime.normalize(plus_two).tzinfo is UTC


class TestUtcDatetimeApi(ApiTestCase):
    def _load_task(self, public_id: str) -> Task:
        db = self.open_db()
        try:
            task = db.scalar(select(Task).where(Task.public_id == public_id))
            assert task is not None
            return task
        finally:
            db.close()

    def test_orm_reads_come_back_aware_utc(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={"title": "Aware", "due_at": "2026-12-20T10:00:00Z"},
            expect_status=201,
        ).json()
        task = self._load_task(created["id"])
        assert task.created_at.tzinfo is UTC
        assert task.due_at == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    def test_offset_input_is_stored_as_the_same_instant(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={"title": "Offset", "due_at": "2026-12-20T10:00:00+02:00"},
            expect_status=201,
        ).json()
        task_id = created["id"]
        assert self._load_task(task_id).due_at == datetime(
            2026, 12, 20, 8, 0, tzinfo=UTC
        )
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["due_at"] == (
            "2026-12-20T08:00:00Z"
        )