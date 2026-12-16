"""Personal progress stats (/api/me/stats)."""

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.models import Task, TaskEvent, User
from waymark.security import password_hasher


class TestMeStats(ApiTestCase):
    def _patch_task(self, public_id: str, **fields: object) -> None:
        db = self.open_db()
        try:
            task = db.scalar(select(Task).where(Task.public_id == public_id))
            assert task is not None
            for key, value in fields.items():
                setattr(task, key, value)
            db.commit()
        finally:
            db.close()

    def _add_status_event(
        self,
        public_id: str,
        *,
        to_status: str,
        created_at: datetime,
        actor_user_id: int,
        actor_token_id: int | None = None,
        from_status: str = "backlog",
    ) -> None:
        db = self.open_db()
        try:
            task = db.scalar(select(Task).where(Task.public_id == public_id))
            assert task is not None
            event = TaskEvent(
                task_id=task.id,
                type="status_changed",
                actor_user_id=actor_user_id,
                actor_token_id=actor_token_id,
                payload_json=json.dumps({"from": from_status, "to": to_status}),
                created_at=created_at,
            )
            db.add(event)
            db.commit()
        finally:
            db.close()

    def _user_without_membership(
        self, email: str, display_name: str, password: str | None = None
    ) -> User:
        db = self.open_db()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(password or "password123"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            db.expunge(user)
            return user
        finally:
            db.close()

    def test_me_stats_require_auth(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.http.get("/api/me/stats", expect_status=401)

    def test_me_stats_empty_workspace_zeros(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        body = self.http.get("/api/me/stats").json()
        assert body["window_days"] == 7
        assert body["throughput"] == {"completed": 0, "prior_completed": 0, "delta": 0}
        assert body["completion_rate"] == {
            "done": 0,
            "failed": 0,
            "cancelled": 0,
            "rate": None,
        }
        assert body["cycle_time"] == {"sample_size": 0, "median_hours": None}
        assert body["wip"]["open"] == 0
        assert body["blocked"]["count"] == 0
        assert body["failed"] == {"count": 0, "in_window": 0}
        assert body["priority"] == {"p1_p2_open": 0, "p1_p2_done_in_window": 0}
        assert body["streak"] == {"current_days": 0, "active_days_in_window": 0}
        assert body["actor_mix"] == {"agent_completions": 0, "human_completions": 0}
        assert body["claims"] == {"active": 0, "expired": 0}
        assert body["outcomes"] == {"with_outcome": 0, "without_outcome": 0}
        assert body["shared"] == {
            "owned_completions": 0,
            "shared_with_me_completions": 0,
        }
        assert len(body["completions_by_day"]) == 7
        assert all(point["count"] == 0 for point in body["completions_by_day"])

    def test_me_stats_throughput_wip_blocked_completion_rate(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        now = datetime.now(UTC)

        done_a = self.http.post(
            "/api/tasks", json={"title": "Done A", "priority": 1}, expect_status=201
        ).json()["id"]
        done_b = self.http.post(
            "/api/tasks", json={"title": "Done B", "priority": 3}, expect_status=201
        ).json()["id"]
        failed = self.http.post(
            "/api/tasks", json={"title": "Failed one", "priority": 2}, expect_status=201
        ).json()["id"]
        blocked = self.http.post(
            "/api/tasks", json={"title": "Blocked one", "priority": 1}, expect_status=201
        ).json()["id"]
        open_old = self.http.post(
            "/api/tasks", json={"title": "Old open", "priority": 2}, expect_status=201
        ).json()["id"]
        cancelled = self.http.post(
            "/api/tasks", json={"title": "Cancelled", "priority": 4}, expect_status=201
        ).json()["id"]
        self.http.post("/api/tasks", json={"title": "Never started"}, expect_status=201)

        self.http.post(f"/api/tasks/{done_a}/status", json={"status": "done"})
        self.http.post(f"/api/tasks/{done_b}/status", json={"status": "done"})
        self.http.post(f"/api/tasks/{failed}/status", json={"status": "failed"})
        self.http.post(f"/api/tasks/{blocked}/status", json={"status": "blocked"})
        self.http.post(f"/api/tasks/{cancelled}/status", json={"status": "cancelled"})

        self._patch_task(done_a, completed_at=now - timedelta(days=2))
        self._patch_task(done_b, completed_at=now - timedelta(days=10))
        self._patch_task(failed, updated_at=now - timedelta(hours=3))
        self._patch_task(cancelled, cancelled_at=now - timedelta(days=1))
        self._patch_task(open_old, created_at=now - timedelta(days=40))

        body = self.http.get("/api/me/stats?window_days=7").json()

        assert body["throughput"]["completed"] == 1
        assert body["throughput"]["prior_completed"] == 1
        assert body["throughput"]["delta"] == 0
        assert body["completion_rate"]["done"] == 1
        assert body["completion_rate"]["failed"] == 1
        assert body["completion_rate"]["cancelled"] == 1
        assert body["completion_rate"]["rate"] == 1 / 3
        assert body["wip"]["open"] == 4
        assert body["wip"]["open_older_than_30d"] >= 1
        assert body["blocked"]["count"] == 1
        assert body["failed"]["count"] == 1
        assert body["failed"]["in_window"] == 1
        assert body["priority"]["p1_p2_open"] >= 2
        assert body["priority"]["p1_p2_done_in_window"] == 1
        assert len(body["completions_by_day"]) == 7
        assert sum(point["count"] for point in body["completions_by_day"]) == 1
        expected_day = (now - timedelta(days=2)).date().isoformat()
        assert any(
            point["day"] == expected_day and point["count"] == 1
            for point in body["completions_by_day"]
        )

    def test_me_stats_cycle_time_median(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        now = datetime.now(UTC)

        t1 = self.http.post(
            "/api/tasks", json={"title": "Cycle short"}, expect_status=201
        ).json()["id"]
        t2 = self.http.post(
            "/api/tasks", json={"title": "Cycle long"}, expect_status=201
        ).json()["id"]
        t3 = self.http.post(
            "/api/tasks", json={"title": "No start event"}, expect_status=201
        ).json()["id"]

        for tid in (t1, t2, t3):
            self.http.post(f"/api/tasks/{tid}/status", json={"status": "done"})

        self._patch_task(t1, completed_at=now - timedelta(hours=1))
        self._patch_task(t2, completed_at=now - timedelta(hours=1))
        self._patch_task(t3, completed_at=now - timedelta(hours=1))

        self._add_status_event(
            t1,
            to_status="in_progress",
            created_at=now - timedelta(hours=5),
            actor_user_id=user["id"],
        )
        self._add_status_event(
            t2,
            to_status="in_progress",
            created_at=now - timedelta(hours=13),
            actor_user_id=user["id"],
        )

        cycle = self.http.get("/api/me/stats?window_days=7").json()["cycle_time"]
        assert cycle["sample_size"] == 2
        assert cycle["median_hours"] == 8.0

    def test_me_stats_agent_vs_human_actor_mix(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        now = datetime.now(UTC)

        human_task = self.http.post(
            "/api/tasks", json={"title": "Human done"}, expect_status=201
        ).json()["id"]
        agent_task = self.http.post(
            "/api/tasks", json={"title": "Agent done"}, expect_status=201
        ).json()["id"]

        self.http.post(f"/api/tasks/{human_task}/status", json={"status": "done"})
        self.http.post(
            f"/api/tasks/{agent_task}/claim",
            json={"lease_seconds": 120},
            headers=self.bearer(raw),
        )
        self.http.post(
            f"/api/tasks/{agent_task}/status",
            json={"status": "done"},
            headers=self.bearer(raw),
        )

        self._patch_task(human_task, completed_at=now - timedelta(hours=2))
        self._patch_task(agent_task, completed_at=now - timedelta(hours=2))

        mix = self.http.get("/api/me/stats?window_days=7").json()["actor_mix"]
        assert mix["human_completions"] >= 1
        assert mix["agent_completions"] >= 1
        assert token_id > 0

    def test_me_stats_shared_vs_owned_completions(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        now = datetime.now(UTC)

        owned = self.http.post(
            "/api/tasks", json={"title": "Mine done"}, expect_status=201
        ).json()["id"]
        self.http.post(f"/api/tasks/{owned}/status", json={"status": "done"})
        self._patch_task(owned, completed_at=now - timedelta(hours=4))

        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        shared = self.http.post(
            "/api/tasks", json={"title": "Shared board"}, expect_status=201
        ).json()["id"]
        self.http.post(
            f"/api/tasks/{shared}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )
        self.http.post(f"/api/tasks/{shared}/status", json={"status": "done"})
        self._patch_task(shared, completed_at=now - timedelta(hours=3))

        self.logout()
        self.login(email="alex@example.com", password="password123")

        body = self.http.get("/api/me/stats?window_days=7").json()
        assert body["shared"]["owned_completions"] == 0
        assert body["shared"]["shared_with_me_completions"] == 1
        assert body["throughput"]["completed"] == 0
        assert alex.id > 0

    def test_me_stats_claims_active_and_expired(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, token_id = self.mint_api_token(user_id=user["id"])
        now = datetime.now(UTC)

        active_id = self.http.post(
            "/api/tasks", json={"title": "Active claim"}, expect_status=201
        ).json()["id"]
        expired_id = self.http.post(
            "/api/tasks", json={"title": "Expired claim"}, expect_status=201
        ).json()["id"]

        self.http.post(
            f"/api/tasks/{active_id}/claim",
            json={"lease_seconds": 600},
            headers=self.bearer(raw),
        )
        self.http.post(
            f"/api/tasks/{expired_id}/claim",
            json={"lease_seconds": 60},
            headers=self.bearer(raw),
        )
        self._patch_task(
            expired_id,
            claimed_by_token_id=token_id,
            claim_expires_at=now - timedelta(minutes=5),
        )

        claims = self.http.get("/api/me/stats").json()["claims"]
        assert claims["active"] == 1
        assert claims["expired"] == 1

    def test_me_stats_outcomes_and_window_30(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        schema = {
            "type": "object",
            "properties": {"summary": {"type": "string"}},
            "required": ["summary"],
            "additionalProperties": False,
        }
        with_out = self.http.post(
            "/api/tasks",
            json={"title": "With outcome", "outcome_schema": schema},
            expect_status=201,
        ).json()["id"]
        without = self.http.post(
            "/api/tasks", json={"title": "No outcome"}, expect_status=201
        ).json()["id"]

        self.http.post(
            f"/api/tasks/{with_out}/status",
            json={"status": "done", "outcome": {"summary": "demo-api ok"}},
        )
        self.http.post(f"/api/tasks/{without}/status", json={"status": "done"})

        body = self.http.get("/api/me/stats?window_days=30").json()
        assert body["window_days"] == 30
        assert body["outcomes"]["with_outcome"] == 1
        assert body["outcomes"]["without_outcome"] == 1

    def test_me_stats_rejects_invalid_window(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.get("/api/me/stats?window_days=0", expect_status=422)
        self.http.get("/api/me/stats?window_days=91", expect_status=422)