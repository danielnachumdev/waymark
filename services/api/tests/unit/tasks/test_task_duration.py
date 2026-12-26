"""Optional task duration_minutes for timed calendar events."""

from tests.unit.base import ApiTestCase


class TestTaskDuration(ApiTestCase):
    def test_create_get_and_clear_duration(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Demo standup",
                "due_at": "2026-12-24T14:00:00Z",
                "due_horizon": "exact",
                "duration_minutes": 45,
            },
            expect_status=201,
        ).json()
        assert created["duration_minutes"] == 45
        detail = self.http.get(f"/api/tasks/{created['id']}").json()["task"]
        assert detail["duration_minutes"] == 45

        cleared = self.http.patch(
            f"/api/tasks/{created['id']}",
            json={"clear_duration_minutes": True},
        ).json()
        assert cleared["duration_minutes"] is None

    def test_duration_requires_due_and_rejects_invalid(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        self.http.post(
            "/api/tasks",
            json={"title": "No due", "duration_minutes": 30},
            expect_status=422,
        )
        task_id = self.http.post(
            "/api/tasks", json={"title": "Bare"}, expect_status=201
        ).json()["id"]
        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"duration_minutes": 30},
            expect_status=400,
        )
        due_id = self.http.post(
            "/api/tasks",
            json={"title": "Timed", "due_at": "2026-12-24T14:00:00Z"},
            expect_status=201,
        ).json()["id"]
        for bad in (0, -15, 1.5, 10081, True):
            self.http.patch(
                f"/api/tasks/{due_id}",
                json={"duration_minutes": bad},
                expect_status=422,
            )

    def test_clear_due_clears_duration(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        task_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Clear due",
                "due_at": "2026-12-24T14:00:00Z",
                "duration_minutes": 90,
            },
            expect_status=201,
        ).json()["id"]
        cleared = self.http.patch(
            f"/api/tasks/{task_id}", json={"clear_due_at": True}
        ).json()
        assert cleared["due_at"] is None
        assert cleared["duration_minutes"] is None

    def test_horizon_change_resets_all_day_unless_overridden(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        task_id = self.http.post(
            "/api/tasks",
            json={
                "title": "Demo week",
                "due_at": "2026-12-26T21:59:59Z",
                "due_horizon": "week",
            },
            expect_status=201,
        ).json()["id"]
        detail = self.http.get(f"/api/tasks/{task_id}").json()["task"]
        assert detail["calendar_all_day"] is True

        exact = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"due_at": "2026-12-24T14:00:00Z", "due_horizon": "exact"},
        ).json()
        assert exact["calendar_all_day"] is False

        kept = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "due_at": "2026-12-26T21:59:59Z",
                "due_horizon": "week",
                "calendar_all_day": False,
            },
        ).json()
        assert kept["calendar_all_day"] is False

    def test_rejects_duration_with_clear_flags(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        task_id = self.http.post(
            "/api/tasks",
            json={"title": "Flags", "due_at": "2026-12-24T14:00:00Z"},
            expect_status=201,
        ).json()["id"]
        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"duration_minutes": 20, "clear_duration_minutes": True},
            expect_status=422,
        )
        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"clear_due_at": True, "duration_minutes": 20},
            expect_status=422,
        )
