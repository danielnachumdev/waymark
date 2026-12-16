"""Viewer-aware task unread: session actors skip themselves; tokens mark all."""

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.models import Task, User
from waymark.security import password_hasher


class TestTaskUnread(ApiTestCase):
    def _bare_user(
        self, *, email: str, display_name: str, password: str
    ) -> User:
        db = self.open_db()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            db.expunge(user)
            return user
        finally:
            db.close()
    def test_session_owner_update_does_not_unread_for_self(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        task = self.http.post(
            "/api/tasks", json={"title": "Ledger sync", "priority": 2}, expect_status=201
        ).json()
        assert task["unread"] is False
        task_id = task["id"]

        patched = self.http.patch(
            f"/api/tasks/{task_id}", json={"description": "my edit"}
        )
        assert patched.json()["unread"] is False

        row = next(t for t in self.http.get("/api/tasks").json() if t["id"] == task_id)
        assert row["unread"] is False

        orm = self.task_by_public_id(task_id)
        assert orm.unread is True
        assert orm.unread_except_user_id is not None

    def test_sharee_sees_unread_after_owner_session_update(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Shared unread"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        patched = self.http.patch(
            f"/api/tasks/{task_id}", json={"description": "owner edit"}
        )
        assert patched.json()["unread"] is False

        self.logout()
        self.login(email="alex@example.com", password="password123")

        row = next(
            t
            for t in self.http.get("/api/tasks?roots_only=true").json()
            if t["id"] == task_id
        )
        assert row["unread"] is True

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["unread"] is True

    def test_api_token_update_marks_unread_for_token_owner(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Agent work"}, expect_status=201
        ).json()["id"]
        raw, _token_id = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 120},
            headers=headers,
        )

        patched = self.http.patch(
            f"/api/tasks/{task_id}",
            json={"description": "agent update"},
            headers=headers,
        )
        assert patched.json()["unread"] is True

        row = next(
            t for t in self.http.get("/api/tasks").json() if t["id"] == task_id
        )
        assert row["unread"] is True

        orm = self.task_by_public_id(task_id)
        assert orm.unread is True
        assert orm.unread_except_user_id is None

    def test_status_and_comment_set_shared_bit_but_skip_session_actor(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Status work"}, expect_status=201
        ).json()["id"]

        status = self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "in_progress"}
        )
        assert status.json()["unread"] is False
        assert self.task_by_public_id(task_id).unread is True

        self.http.post(f"/api/tasks/{task_id}/read")
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "ping"},
            expect_status=201,
        )
        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["unread"] is False
        assert self.task_by_public_id(task_id).unread is True

    def test_artifact_add_sets_shared_bit_but_skips_session_actor(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "With artifact"}, expect_status=201
        ).json()["id"]

        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hello"},
            expect_status=201,
        )
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["unread"] is False
        assert self.task_by_public_id(task_id).unread is True

    def test_mark_read_on_view_endpoint_is_idempotent(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        user = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Read me"}, expect_status=201
        ).json()["id"]
        raw, _ = self.mint_api_token(user_id=user["id"], name="demo-api")
        headers = self.bearer(raw)

        self.http.post(
            f"/api/tasks/{task_id}/claim",
            json={"lease_seconds": 120},
            headers=headers,
        )
        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"title": "Read me now"},
            headers=headers,
        )
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["unread"] is True

        first = self.http.post(f"/api/tasks/{task_id}/read")
        assert first.json()["unread"] is False
        orm = self.task_by_public_id(task_id)
        assert orm.unread is False
        assert orm.unread_except_user_id is None

        second = self.http.post(f"/api/tasks/{task_id}/read")
        assert second.json()["unread"] is False

    def test_manual_mark_unread_is_visible_to_actor(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Toggle"}, expect_status=201
        ).json()["id"]
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["unread"] is False

        self.http.patch(f"/api/tasks/{task_id}", json={"description": "self edit"})
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["unread"] is False

        first = self.http.post(f"/api/tasks/{task_id}/unread")
        assert first.json()["unread"] is True
        assert self.task_by_public_id(task_id).unread_except_user_id is None

        second = self.http.post(f"/api/tasks/{task_id}/unread")
        assert second.json()["unread"] is True

        cleared = self.http.post(f"/api/tasks/{task_id}/read")
        assert cleared.json()["unread"] is False

    def test_mapper_except_semantics_without_sharee(
        self, tmp_path, monkeypatch
    ) -> None:
        """Direct ORM/mapper check when sharing setup is not needed."""
        from waymark.api.tasks.task_response_mapper import TaskResponseMapper

        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Mapper"}, expect_status=201
        ).json()["id"]
        self.http.patch(f"/api/tasks/{task_id}", json={"description": "x"})

        db = self.open_db()
        try:
            task = db.scalar(select(Task).where(Task.public_id == task_id))
            assert task is not None
            mapper = TaskResponseMapper(db)
            assert mapper.unread_for(task, viewer_user_id=owner["id"]) is False
            assert mapper.unread_for(task, viewer_user_id=owner["id"] + 999) is True
            assert mapper.unread_for(task, viewer_user_id=None) is True
        finally:
            db.close()