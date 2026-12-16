"""Persist due_horizon intent alongside due_at for date-mode sections."""

from tests.unit.base import ApiTestCase


class TestDueHorizon(ApiTestCase):
    def test_patch_next_week_horizon_is_accepted(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Next week chip"}, expect_status=201
        ).json()["id"]
        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "due_at": "2026-11-28T12:00:00Z",
                "due_horizon": "next_week",
            },
        )
        assert patched.json()["due_horizon"] == "next_week"

    def test_patch_next_month_horizon_is_accepted(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Next month chip"}, expect_status=201
        ).json()["id"]
        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "due_at": "2026-12-31T12:00:00Z",
                "due_horizon": "next_month",
            },
        )
        assert patched.json()["due_horizon"] == "next_month"

    def test_patch_horizon_chip_persists_due_horizon(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Quarterly wrap"}, expect_status=201
        ).json()["id"]

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "due_at": "2026-12-31T21:59:59.999Z",
                "due_horizon": "year",
            },
        )
        body = patched.json()
        assert body["due_horizon"] == "year"
        assert body["due_at"] is not None

        detail = self.http.get(f"/api/tasks/{task_id}").json()["task"]
        assert detail["due_horizon"] == "year"

    def test_patch_due_at_alone_defaults_horizon_to_exact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Exact due"}, expect_status=201
        ).json()["id"]

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"due_at": "2026-12-15T12:00:00Z"},
        )
        assert patched.json()["due_horizon"] == "exact"

    def test_clear_due_clears_horizon(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Clear me",
                "due_at": "2026-12-31T21:59:59.999Z",
                "due_horizon": "quarter",
            },
            expect_status=201,
        )
        assert created.json()["due_horizon"] == "quarter"

        cleared = self.http.patch(
            f"/api/tasks/{created.json()['id']}",
            json={"clear_due_at": True},
        )
        assert cleared.json()["due_at"] is None
        assert cleared.json()["due_horizon"] is None

    def test_create_with_due_at_without_horizon_is_exact(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={"title": "API due", "due_at": "2026-06-01T12:00:00Z"},
            expect_status=201,
        )
        assert created.json()["due_horizon"] == "exact"

    def test_rejects_invalid_due_horizon(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Bad horizon"}, expect_status=201
        ).json()["id"]
        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"due_at": "2026-12-31T12:00:00Z", "due_horizon": "sometime"},
            expect_status=422,
        )