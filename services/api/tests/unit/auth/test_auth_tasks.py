from tests.unit.base import ApiTestCase


class TestAuthTasks(ApiTestCase):
    def test_bootstrap_login_and_tasks(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)

        status = self.http.get("/api/auth/status").json()
        assert status["bootstrapped"] is False

        boot = self.http.post(
            "/api/auth/bootstrap",
            json={
                "email": self.default_email,
                "display_name": self.default_display_name,
                "password": self.default_password,
            },
        ).json()
        assert boot["email"] == self.default_email

        self.http.get("/api/auth/me")

        created = self.http.post(
            "/api/tasks",
            json={
                "title": "Ship UI",
                "priority": 1,
                "description": "Human control plane",
            },
            expect_status=201,
        )
        task_id = created.json()["id"]

        listed = self.http.get("/api/tasks").json()
        assert len(listed) == 1

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["title"] == "Ship UI"
        assert detail["events"][0]["type"] == "created"

        status_res = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}
        ).json()
        assert status_res["status"] == "done"

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "done"},
            expect_status=201,
        )

        detail2 = self.http.get(f"/api/tasks/{task_id}").json()
        assert len(detail2["artifacts"]) == 1
        assert any(e["type"] == "status_changed" for e in detail2["events"])

    def test_task_status_on_hold(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks", json={"title": "Paused work", "priority": 3}, expect_status=201
        )
        task_id = created.json()["id"]

        hold = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "on_hold"}
        ).json()
        assert hold["status"] == "on_hold"
        assert hold["completed_at"] is None
        assert hold["cancelled_at"] is None

        self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "paused"}, expect_status=422
        )

    def test_task_status_failed_with_last_error(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks", json={"title": "Agent job", "priority": 2}, expect_status=201
        )
        task_id = created.json()["id"]

        body = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "failed", "last_error": "tool timed out after 30s"},
        ).json()
        assert body["status"] == "failed"
        assert body["last_error"] == "tool timed out after 30s"
        assert body["completed_at"] is None
        assert body["cancelled_at"] is None

        events = self.http.get(f"/api/tasks/{task_id}").json()["events"]
        status_events = [e for e in events if e["type"] == "status_changed"]
        assert status_events
        assert "tool timed out after 30s" in (status_events[0]["payload_json"] or "")

        reopen = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "backlog"}
        ).json()
        assert reopen["status"] == "backlog"
        assert reopen["last_error"] is None

    def test_task_status_blocked_with_optional_reason(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={"title": "Waiting on vendor", "priority": 2},
            expect_status=201,
        )
        task_id = created.json()["id"]

        body = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "blocked", "reason": "waiting on ACME invoice"},
        ).json()
        assert body["status"] == "blocked"
        assert body["status_reason"] == "waiting on ACME invoice"
        assert body["last_error"] is None

        status_events = [
            e
            for e in self.http.get(f"/api/tasks/{task_id}").json()["events"]
            if e["type"] == "status_changed"
        ]
        assert status_events
        assert "waiting on ACME invoice" in (status_events[0]["payload_json"] or "")

        hold = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "on_hold", "reason": "paused until Q2"},
        ).json()
        assert hold["status"] == "on_hold"
        assert hold["status_reason"] == "paused until Q2"

        reopen = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "in_progress"}
        ).json()
        assert reopen["status"] == "in_progress"
        assert reopen["status_reason"] is None

    def test_task_status_pause_reason_optional_and_ignored_elsewhere(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post(
            "/api/tasks",
            json={"title": "Optional reason", "priority": 3},
            expect_status=201,
        )
        task_id = created.json()["id"]

        hold = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "on_hold"}
        ).json()
        assert hold["status"] == "on_hold"
        assert hold["status_reason"] is None

        blocked = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "blocked", "reason": "  needs design sign-off  "},
        ).json()
        assert blocked["status_reason"] == "needs design sign-off"

        done = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "backlog", "reason": "should not stick"},
        ).json()
        assert done["status"] == "backlog"
        assert done["status_reason"] is None