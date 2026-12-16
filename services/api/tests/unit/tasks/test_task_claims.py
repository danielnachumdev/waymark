from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase
from waymark.models import Task


class TestTaskClaims(ApiTestCase):
    def _create_task(self) -> str:
        return self.http.post(
            "/api/tasks", json={"title": "Agent work", "priority": 2}, expect_status=201
        ).json()["id"]

    def test_token_claim_release_and_events(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        body = self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 120},
            headers=headers,
        ).json()
        assert body["claimed_by_token_id"] == token_id
        assert body["claim_expires_at"] is not None

        detail = self.http.get(f"/api/tasks/{task_id}", headers=headers).json()
        events = detail["events"]
        types = [e["type"] for e in events]
        assert "claimed" in types
        claimed_events = [e for e in events if e["type"] == "claimed"]
        assert claimed_events[0]["actor_token_id"] == token_id
        assert claimed_events[0]["actor_token_name"] == "demo-api"
        assert claimed_events[0]["actor_role_name"] == "agent_worker"
        assert body["claimed_by_token_name"] == "demo-api"
        assert detail["task"]["claimed_by_token_name"] == "demo-api"

        released = self.http.post(
            f"/api/tasks/{task_id}/release", headers=headers
        ).json()
        assert released["claimed_by_token_id"] is None
        assert released["claim_expires_at"] is None

        types2 = [
            e["type"]
            for e in self.http.get(f"/api/tasks/{task_id}", headers=headers).json()[
                "events"
            ]
        ]
        assert "released" in types2

    def test_task_detail_events_include_actor_token_name(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        task_id = self.http.post(
            "/api/tasks",
            json={"title": "Token-authored task", "priority": 3},
            headers=headers,
            expect_status=201,
        ).json()["id"]

        created_events = [
            e
            for e in self.http.get(f"/api/tasks/{task_id}").json()["events"]
            if e["type"] == "created"
        ]
        assert created_events
        assert created_events[0]["actor_token_id"] == token_id
        assert created_events[0]["actor_token_name"] == "demo-api"
        assert created_events[0]["actor_role_name"] == "agent_worker"

    def test_claim_lease_timeline_events_include_actor_role(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 60},
            headers=headers,
        )
        self.http.post(
            f"/api/tasks/{task_id}/heartbeat",
            json={"lease_seconds": 120},
            headers=headers,
        )
        self.http.post(f"/api/tasks/{task_id}/release", headers=headers)

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        by_type = {e["type"]: e for e in detail["events"]}
        for event_type in ("claimed", "claim_renewed", "released"):
            event = by_type[event_type]
            assert event["actor_token_id"] == token_id
            assert event["actor_token_name"] == "demo-api"
            assert event["actor_role_name"] == "agent_worker"
        assert detail["task"]["claimed_by_token_id"] is None
        assert detail["task"]["claimed_by_token_name"] is None

    def test_double_claim_rejected_while_lease_valid(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw_a, _ = self.mint_api_token(user_id=user["id"], name="agent-a")
        raw_b, _ = self.mint_api_token(user_id=user["id"], name="agent-b")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_a))
        self.http.post(
            f"/api/tasks/{task_id}/claim",
            headers=self.bearer(raw_b),
            expect_status=409,
        )

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        task = detail["task"]
        assert task["last_error"] == "Task is claimed by another agent"
        failed_events = [e for e in detail["events"] if e["type"] == "claim_failed"]
        assert failed_events
        assert "Task is claimed by another agent" in (
            failed_events[0]["payload_json"] or ""
        )

    def test_heartbeat_without_claim_records_last_error(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, _ = self.mint_api_token(user_id=user["id"], name="demo-api")

        self.http.post(
            f"/api/tasks/{task_id}/heartbeat",
            headers=self.bearer(raw),
            expect_status=409,
        )

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["last_error"] == "No active claim to renew"
        assert any(e["type"] == "heartbeat_failed" for e in detail["events"])

    def test_release_by_other_token_records_last_error(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw_a, _ = self.mint_api_token(user_id=user["id"], name="agent-a")
        raw_b, _ = self.mint_api_token(user_id=user["id"], name="agent-b")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_a))
        self.http.post(
            f"/api/tasks/{task_id}/release",
            headers=self.bearer(raw_b),
            expect_status=409,
        )

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["last_error"] == "Task is claimed by another agent"
        assert any(e["type"] == "release_failed" for e in detail["events"])

    def test_successful_claim_clears_last_error(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw_a, token_a = self.mint_api_token(user_id=user["id"], name="agent-a")
        raw_b, _ = self.mint_api_token(user_id=user["id"], name="agent-b")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_a))
        self.http.post(
            f"/api/tasks/{task_id}/claim",
            headers=self.bearer(raw_b),
            expect_status=409,
        )

        db = self.open_db()
        try:
            task = db.get(Task, self.internal_task_id(task_id))
            assert task is not None
            task.claimed_by_token_id = token_a
            task.claim_expires_at = datetime.now(UTC) - timedelta(seconds=5)
            db.commit()
        finally:
            db.close()

        reclaimed = self.http.post(
            f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_b)
        )
        assert reclaimed.json()["last_error"] is None

    def test_expired_lease_can_be_reclaimed(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw_a, token_a = self.mint_api_token(user_id=user["id"], name="agent-a")
        raw_b, token_b = self.mint_api_token(user_id=user["id"], name="agent-b")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_a))

        db = self.open_db()
        try:
            task = db.get(Task, self.internal_task_id(task_id))
            assert task is not None
            task.claimed_by_token_id = token_a
            task.claim_expires_at = datetime.now(UTC) - timedelta(seconds=5)
            db.commit()
        finally:
            db.close()

        reclaimed = self.http.post(
            f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_b)
        )
        assert reclaimed.json()["claimed_by_token_id"] == token_b

    def test_heartbeat_renews_lease(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, _ = self.mint_api_token(user_id=user["id"])
        headers = self.bearer(raw)

        claimed = self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 60},
            headers=headers,
        )
        first_expiry = claimed.json()["claim_expires_at"]

        renewed = self.http.post(
            f"/api/tasks/{task_id}/heartbeat",
            json={"lease_seconds": 600},
            headers=headers,
        )
        assert renewed.json()["claim_expires_at"] != first_expiry

        detail = self.http.get(f"/api/tasks/{task_id}", headers=headers).json()
        assert any(e["type"] == "claim_renewed" for e in detail["events"])

    def test_session_cannot_claim_but_can_override_release(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, token_id = self.mint_api_token(user_id=user["id"])

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw))
        self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 60},
            expect_status=400,
        )

        override = self.http.post(f"/api/tasks/{task_id}/release").json()
        assert override["claimed_by_token_id"] is None

        claimed_events = [
            e
            for e in self.http.get(f"/api/tasks/{task_id}").json()["events"]
            if e["type"] == "claimed"
        ]
        assert claimed_events
        assert claimed_events[0]["actor_token_id"] == token_id

    def test_agent_without_claim_cannot_patch_or_set_status(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, _ = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Should fail"},
            headers=headers,
            expect_status=409,
        )
        assert patched.json()["detail"] == "Active claim required"

        status_res = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "in_progress"},
            headers=headers,
            expect_status=409,
        )
        assert status_res.json()["detail"] == "Active claim required"

        self.http.get(f"/api/tasks/{task_id}", headers=headers)
        self.http.post(
            "/api/tasks",
            json={"title": "No lease needed"},
            headers=headers,
            expect_status=201,
        )

    def test_agent_with_claim_can_patch_and_set_status(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        claimed = self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 120},
            headers=headers,
        )
        assert claimed.json()["claimed_by_token_id"] == token_id

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Agent updated"},
            headers=headers,
        )
        assert patched.json()["title"] == "Agent updated"

        status_res = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "in_progress"},
            headers=headers,
        )
        assert status_res.json()["status"] == "in_progress"

    def test_second_agent_blocked_from_writes_while_lease_held(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw_a, _ = self.mint_api_token(user_id=user["id"], name="agent-a")
        raw_b, _ = self.mint_api_token(user_id=user["id"], name="agent-b")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw_a))

        denied = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Hijack"},
            headers=self.bearer(raw_b),
            expect_status=409,
        )
        assert denied.json()["detail"] == "Active claim required"

        denied_status = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "blocked"},
            headers=self.bearer(raw_b),
            expect_status=409,
        )
        assert denied_status.json()["detail"] == "Active claim required"

    def test_session_user_can_write_while_agent_holds_lease(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, _ = self.mint_api_token(user_id=user["id"], name="demo-api")

        self.http.post(f"/api/tasks/{task_id}/claim", headers=self.bearer(raw))

        patched = self.http.patch(
            f"/api/tasks/{task_id}", json={"title": "Human override"}
        )
        assert patched.json()["title"] == "Human override"

        status_res = self.http.post(
            f"/api/tasks/{task_id}/status",
            json={"status": "on_hold"},
        )
        assert status_res.json()["status"] == "on_hold"
        assert status_res.json()["claimed_by_token_id"] is not None

    def test_expired_lease_blocks_agent_write_until_reclaim(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self._create_task()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        self.http.post(f"/api/tasks/{task_id}/claim", headers=headers)

        db = self.open_db()
        try:
            task = db.get(Task, self.internal_task_id(task_id))
            assert task is not None
            task.claimed_by_token_id = token_id
            task.claim_expires_at = datetime.now(UTC) - timedelta(seconds=5)
            db.commit()
        finally:
            db.close()

        blocked = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Stale lease"},
            headers=headers,
            expect_status=409,
        )
        assert blocked.json()["detail"] == "Active claim required"

        self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 120},
            headers=headers,
        )

        ok = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "After reclaim"},
            headers=headers,
        )
        assert ok.json()["title"] == "After reclaim"