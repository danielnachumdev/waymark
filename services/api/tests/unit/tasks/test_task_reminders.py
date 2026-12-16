"""Due reminders: API + ICS VALARM."""

from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase
from waymark.reminders import ReminderOffset
from waymark.schemas.reminders import TaskReminder


def _due(days: int = 30) -> str:
    when = datetime.now(UTC).replace(hour=17, minute=0, second=0, microsecond=0)
    return (when + timedelta(days=days)).isoformat().replace("+00:00", "Z")


class TestTaskReminders(ApiTestCase):
    def test_reminders_require_due(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.post(
            "/api/tasks",
            json={
                "title": "No due",
                "reminders": [{"amount": 1, "unit": "weeks"}],
            },
            expect_status=422,
        )

    def test_set_and_clear_reminders(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Plan ahead",
                "due_at": _due(60),
                "reminders": [
                    {"amount": 1, "unit": "months"},
                    {"amount": 2, "unit": "weeks"},
                ],
            },
            expect_status=201,
        )
        body = created.json()
        assert len(body["reminders"]) == 2
        assert body["reminders_summary"]
        assert "month" in body["reminders_summary"].lower()
        task_id = body["id"]

        cleared = self.http.patch(
            f"/api/tasks/{task_id}", json={"clear_reminders": True}
        )
        assert cleared.json()["reminders"] == []
        assert cleared.json()["reminders_summary"] is None

    def test_clear_due_clears_reminders(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Clear due",
                "due_at": _due(10),
                "reminders": [{"amount": 1, "unit": "days"}],
            },
            expect_status=201,
        ).json()["id"]
        cleared = self.http.patch(f"/api/tasks/{task_id}", json={"clear_due_at": True})
        assert cleared.json()["due_at"] is None
        assert cleared.json()["reminders"] == []

    def test_ics_includes_valarm(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        due = _due(40)
        self.http.post(
            "/api/tasks",
            json={
                "title": "Calendar remind me",
                "due_at": due,
                "reminders": [
                    {"amount": 2, "unit": "weeks"},
                    {"amount": 1, "unit": "days"},
                ],
            },
            expect_status=201,
        )
        feed = self.http.post(
            "/api/me/calendar-feeds",
            json={"name": "calendar", "redacted": False},
            expect_status=201,
        )
        token = feed.json()["token"]
        guest = self.fresh_client()
        ics = self.http_for(guest).get(f"/api/public/calendar/{token}.ics")
        text = ics.body
        assert "BEGIN:VALARM" in text
        assert "TRIGGER:-P14D" in text or "TRIGGER:-P2W" in text
        assert "ACTION:DISPLAY" in text
        assert text.count("BEGIN:VALARM") >= 2


class TestMonthOffsetMath:
    def test_month_offset_math(self) -> None:
        offset = ReminderOffset()
        due = datetime(2026, 6, 15, 17, 0, tzinfo=UTC)
        trig = offset.trigger_at(due, TaskReminder(amount=1, unit="months"))
        assert trig.date().isoformat() == "2026-05-15"