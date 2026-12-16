"""Recurring tasks: advance-in-place on done."""

from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase


def _due(days: int = 0) -> str:
    when = datetime.now(UTC).replace(hour=17, minute=0, second=0, microsecond=0)
    when = when + timedelta(days=days)
    return when.isoformat().replace("+00:00", "Z")


class TestTaskRecurrence(ApiTestCase):
    def test_create_requires_due_for_recurrence(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post(
            "/api/tasks",
            json={
                "title": "No due",
                "recurrence": {"freq": "daily", "interval": 1, "mode": "schedule"},
            },
            expect_status=422,
        )

    def test_complete_advances_daily_schedule(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        due = _due(0)
        task = self.http.post(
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
            expect_status=201,
        ).json()
        assert task["recurrence"]["freq"] == "daily"
        assert task["recurrence_summary"]
        task_id = task["id"]
        prev_due = task["due_at"]

        body = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}
        ).json()
        assert body["status"] == "backlog"
        assert body["completed_at"] is None
        assert body["due_at"] != prev_due
        assert body["recurrence"]["occurrences_done"] == 1

    def test_count_ends_as_terminal_done(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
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
            expect_status=201,
        ).json()["id"]

        body = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}
        ).json()
        assert body["status"] == "done"
        assert body["completed_at"] is not None
        assert body["recurrence"]["occurrences_done"] == 1

    def test_cancel_does_not_advance(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Cancel me",
                "due_at": _due(0),
                "recurrence": {"freq": "weekly", "mode": "schedule"},
            },
            expect_status=201,
        )
        task_id = created.json()["id"]
        prev = created.json()["due_at"]
        body = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "cancelled"}
        ).json()
        assert body["status"] == "cancelled"
        assert body["due_at"] == prev
        assert body["recurrence"]["occurrences_done"] == 0

    def test_clear_recurrence_and_patch(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Patch rec",
                "due_at": _due(1),
                "recurrence": {"freq": "daily", "mode": "schedule"},
            },
            expect_status=201,
        ).json()["id"]
        patched = self.http.patch(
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
        assert patched.json()["recurrence"]["freq"] == "weekly"
        assert patched.json()["recurrence"]["mode"] == "completion"

        cleared = self.http.patch(
            f"/api/tasks/{task_id}", json={"clear_recurrence": True}
        )
        assert cleared.json()["recurrence"] is None

    def test_clear_due_clears_recurrence(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Clear due",
                "due_at": _due(0),
                "recurrence": {"freq": "daily", "mode": "schedule"},
            },
            expect_status=201,
        ).json()["id"]
        cleared = self.http.patch(
            f"/api/tasks/{task_id}", json={"clear_due_at": True}
        )
        assert cleared.json()["due_at"] is None
        assert cleared.json()["recurrence"] is None