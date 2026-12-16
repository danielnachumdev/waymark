from tests.unit.base import ApiTestCase
from waymark.models import User
from waymark.security import password_hasher


class TestBulkTasks(ApiTestCase):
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
    def _create_task(self, title: str, *, priority: int = 3) -> int:
        return self.http.post(
            "/api/tasks",
            json={"title": title, "priority": priority},
            expect_status=201,
        ).json()["id"]

    def test_bulk_update_status_and_priority(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create_task("Blocked A", priority=1)
        b = self._create_task("Blocked B", priority=1)
        self.http.post(f"/api/tasks/{a}/status", json={"status": "blocked"})
        self.http.post(f"/api/tasks/{b}/status", json={"status": "blocked"})

        body = self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [a, b, a], "status": "on_hold", "priority": 3},
        ).json()
        assert len(body) == 2
        assert {row["id"] for row in body} == {a, b}
        assert all(row["status"] == "on_hold" for row in body)
        assert all(row["priority"] == 3 for row in body)

        detail_a = self.http.get(f"/api/tasks/{a}").json()
        types = [e["type"] for e in detail_a["events"]]
        assert "status_changed" in types
        assert "updated" in types

    def test_bulk_update_requires_status_or_priority(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task("Needs field")
        self.http.post("/api/tasks/bulk", json={"task_ids": [task_id]}, expect_status=422)

    def test_bulk_update_unread(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        a = self._create_task("Unread A")
        b = self._create_task("Unread B")
        self.http.post(f"/api/tasks/{a}/unread")
        self.http.post(f"/api/tasks/{b}/unread")
        assert self.http.get(f"/api/tasks/{a}").json()["task"]["unread"] is True

        marked = self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [a, b], "unread": False},
        )
        assert all(row["unread"] is False for row in marked.json())

        restored = self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [a, b], "unread": True},
        )
        assert all(row["unread"] is True for row in restored.json())

    def test_bulk_update_unknown_task_is_404_and_atomic(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task("Known")
        self.http.post(
            "/api/tasks/bulk",
            json={
                "task_ids": [task_id, "00000000-0000-4000-8000-000000000999"],
                "status": "on_hold",
            },
            expect_status=404,
        )
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["status"] == "backlog"

    def test_bulk_update_editor_share_can_write_unowned_denied(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        owned = self._create_task("Owner task")
        shared = self._create_task("Shared task")
        alex = self._bare_user(
            email="alex@example.com",
            display_name="Alex",
            password="password123",
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{shared}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")

        ok = self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [shared], "status": "on_hold"},
        )
        assert ok.json()[0]["status"] == "on_hold"

        self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [owned], "status": "on_hold"},
            expect_status=404,
        )

    def test_bulk_update_viewer_share_cannot_write(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self._create_task("View only")
        viewer = self._bare_user(
            email="viewer@example.com",
            display_name="Viewer",
            password="password123",
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=viewer)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "viewer@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="viewer@example.com", password="password123")
        self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [task_id], "priority": 4},
            expect_status=403,
        )