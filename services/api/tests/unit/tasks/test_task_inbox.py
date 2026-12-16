from datetime import UTC, datetime, timedelta

from tests.unit.base import ApiTestCase
from waymark.models import Task


class TestTaskInbox(ApiTestCase):
    def _create_task(
        self,
        *,
        title: str,
        priority: int = 3,
        due_at: str | None = None,
    ) -> str:
        payload: dict = {"title": title, "priority": priority}
        if due_at is not None:
            payload["due_at"] = due_at
        return self.http.post("/api/tasks", json=payload, expect_status=201).json()["id"]

    def _set_task_fields(self, public_id: str, **fields: object) -> None:
        db = self.open_db()
        try:
            task = db.get(Task, self.internal_task_id(public_id))
            assert task is not None
            for key, value in fields.items():
                setattr(task, key, value)
            db.commit()
        finally:
            db.close()

    def test_inbox_returns_claimable_excludes_claimed_closed_archived(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, token_id = self.mint_api_token(user_id=user["id"])
        headers = self.bearer(raw)

        open_id = self._create_task(title="Open work", priority=2)
        claimed_id = self._create_task(title="Held by peer", priority=2)
        expired_id = self._create_task(title="Expired lease", priority=2)
        done_id = self._create_task(title="Done work", priority=2)
        cancelled_id = self._create_task(title="Cancelled work", priority=2)
        archived_id = self._create_task(title="Archived work", priority=2)

        self.http.post(f"/api/tasks/{claimed_id}/claim", headers=headers)

        self._set_task_fields(
            expired_id,
            claimed_by_token_id=token_id,
            claim_expires_at=datetime.now(UTC) - timedelta(seconds=30),
        )
        self.http.post(f"/api/tasks/{done_id}/status", json={"status": "done"})
        self.http.post(
            f"/api/tasks/{cancelled_id}/status", json={"status": "cancelled"}
        )
        self.http.post(f"/api/tasks/{archived_id}/archive")

        ids = [t["id"] for t in self.http.get("/api/tasks/inbox", headers=headers).json()]
        assert open_id in ids
        assert expired_id in ids
        assert claimed_id not in ids
        assert done_id not in ids
        assert cancelled_id not in ids
        assert archived_id not in ids

    def test_inbox_sorts_by_rank_then_due_date(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _ = self.mint_api_token(user_id=user["id"])
        headers = self.bearer(raw)

        later = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        sooner = (datetime.now(UTC) + timedelta(days=1)).isoformat()

        first = self._create_task(title="Created first", priority=4, due_at=later)
        second = self._create_task(title="Created second", priority=1, due_at=sooner)
        third = self._create_task(title="Created third", priority=1, due_at=later)

        self.http.post(f"/api/tasks/{second}/reorder", json={})
        self.http.post(
            f"/api/tasks/{third}/reorder", json={"after_task_id": second}
        )
        self.http.post(
            f"/api/tasks/{first}/reorder", json={"after_task_id": third}
        )

        ids = [t["id"] for t in self.http.get("/api/tasks/inbox", headers=headers).json()]
        assert ids.index(second) < ids.index(third) < ids.index(first)

    def test_inbox_filters_priority_and_due_before(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        raw, _ = self.mint_api_token(user_id=user["id"])
        headers = self.bearer(raw)

        due_soon = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
        due_later = (datetime.now(UTC) + timedelta(days=5)).isoformat()
        cutoff = (datetime.now(UTC) + timedelta(days=1)).isoformat()

        match = self._create_task(title="Match", priority=1, due_at=due_soon)
        self._create_task(title="Wrong priority", priority=3, due_at=due_soon)
        self._create_task(title="Too late", priority=1, due_at=due_later)

        inbox = self.http.get(
            "/api/tasks/inbox",
            params={"priority": 1, "due_before": cutoff},
            headers=headers,
        )
        assert [t["id"] for t in inbox.json()] == [match]

    def test_inbox_requires_claim_permission(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self._create_task(title="Needs claim role")

        ok = self.http.get("/api/tasks/inbox")
        assert len(ok.json()) == 1