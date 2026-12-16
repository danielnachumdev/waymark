from tests.unit.base import ApiTestCase
from waymark.models import User
from waymark.security import password_hasher


class TestWatchesNotifications(ApiTestCase):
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

    def test_creator_auto_watches_new_task_and_can_unwatch(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Auto watch me"}, expect_status=201
        ).json()["id"]

        assert self.http.get(f"/api/tasks/{task_id}").json()["watching"] is True
        assert self.http.get(f"/api/tasks/{task_id}/watch").json() == {"watching": True}

        self.http.delete(f"/api/tasks/{task_id}/watch", expect_status=204)
        assert self.http.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}
        assert self.http.get(f"/api/tasks/{task_id}").json()["watching"] is False

        self.http.put(f"/api/tasks/{task_id}/watch")
        assert self.http.get(f"/api/tasks/{task_id}/watch").json() == {"watching": True}

        sub_id = self.http.post(
            "/api/tasks",
            json={"title": "Child", "parent_task_id": task_id},
            expect_status=201,
        ).json()["id"]
        assert self.http.get(f"/api/tasks/{sub_id}/watch").json() == {"watching": True}

        ext_id = self.http.post(
            "/api/tasks",
            json={"title": "External", "external_id": "ext-auto-watch-1"},
            expect_status=201,
        ).json()["id"]
        assert self.http.get(f"/api/tasks/{ext_id}/watch").json() == {"watching": True}
        self.http.delete(f"/api/tasks/{ext_id}/watch", expect_status=204)
        idempotent = self.http.post(
            "/api/tasks",
            json={"title": "ignored", "external_id": "ext-auto-watch-1"},
        ).json()
        assert idempotent["id"] == ext_id
        assert self.http.get(f"/api/tasks/{ext_id}/watch").json() == {"watching": False}

        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )
        self.logout()
        self.login(email="alex@example.com", password="password123")
        assert self.http.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}

        self.logout()
        self.login(email=self.default_email)
        raw, _ = self.mint_api_token(user_id=owner["id"], name="demo-api")
        agent_id = self.http.post(
            "/api/tasks",
            headers=self.bearer(raw),
            json={"title": "Agent created"},
            expect_status=201,
        ).json()["id"]
        assert self.http.get(f"/api/tasks/{agent_id}/watch").json() == {"watching": True}

    def test_watch_status_change_creates_notification(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Watched board"}, expect_status=201
        ).json()["id"]

        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")

        assert self.http.put(f"/api/tasks/{task_id}/watch").json() == {"watching": True}
        assert self.http.get(f"/api/tasks/{task_id}").json()["watching"] is True

        self.logout()
        self.login(email=self.default_email)
        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "in_progress"})

        self.logout()
        self.login(email="alex@example.com", password="password123")

        assert self.http.get("/api/notifications/unread-count").json()["count"] == 1

        feed = self.http.get("/api/notifications?unread_only=true").json()
        assert len(feed) == 1
        note = feed[0]
        assert note["kind"] == "status_changed"
        assert note["task_id"] == task_id
        assert note["user_id"] == alex.id
        assert note["read_at"] is None

        marked = self.http.post(f"/api/notifications/{note['id']}/read").json()
        assert marked["read_at"] is not None
        assert self.http.get("/api/notifications/unread-count").json()["count"] == 0

    def test_comment_mentions_and_watchers(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Mention me"}, expect_status=201
        ).json()["id"]

        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        blair = self._user_without_membership(
            "blair@example.com", "Blair", "password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.link_as_collaborator(owner_user_id=owner["id"], contact=blair)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blair@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="blair@example.com", password="password123")
        self.http.post("/api/notifications/read-all")
        self.http.put(f"/api/tasks/{task_id}/watch")

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")

        self.logout()
        self.login(email=self.default_email)
        body = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Please review @alex@example.com — thanks"},
            expect_status=201,
        ).json()
        assert body["mentioned_user_ids"] == [alex.id]
        assert "body" in body

        self.logout()
        self.login(email="alex@example.com", password="password123")
        alex_feed = self.http.get("/api/notifications?unread_only=true").json()
        assert len(alex_feed) == 1
        assert alex_feed[0]["kind"] == "mentioned"

        self.logout()
        self.login(email="blair@example.com", password="password123")
        blair_feed = self.http.get("/api/notifications?unread_only=true").json()
        assert len(blair_feed) == 1
        assert blair_feed[0]["kind"] == "commented"

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        comment_events = [e for e in detail["events"] if e["type"] == "commented"]
        assert len(comment_events) == 1

    def test_unwatch_stops_notifications_and_actor_skipped(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Quiet"}, expect_status=201
        ).json()["id"]
        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")
        self.http.put(f"/api/tasks/{task_id}/watch")
        self.http.delete(f"/api/tasks/{task_id}/watch", expect_status=204)
        assert self.http.get(f"/api/tasks/{task_id}/watch").json() == {"watching": False}

        self.logout()
        self.login(email=self.default_email)
        self.http.put(f"/api/tasks/{task_id}/watch")
        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "done"})

        assert self.http.get("/api/notifications/unread-count").json()["count"] == 0

        self.logout()
        self.login(email="alex@example.com", password="password123")
        assert self.http.get("/api/notifications/unread-count").json()["count"] == 0

    def test_mark_all_read(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Batch"}, expect_status=201
        ).json()["id"]
        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")
        self.http.put(f"/api/tasks/{task_id}/watch")

        self.logout()
        self.login(email=self.default_email)
        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "blocked"})
        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "backlog"})

        self.logout()
        self.login(email="alex@example.com", password="password123")
        assert self.http.get("/api/notifications/unread-count").json()["count"] == 2
        assert self.http.post("/api/notifications/read-all").json()["count"] == 0
        assert self.http.get("/api/notifications/unread-count").json()["count"] == 0

    def test_list_filter_sort_and_filtered_read_all(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Filter feed"}, expect_status=201
        ).json()["id"]
        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")
        self.http.put(f"/api/tasks/{task_id}/watch")

        self.logout()
        self.login(email=self.default_email)
        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "in_progress"})
        self.http.patch(
            f"/api/tasks/{task_id}", json={"priority": 1, "title": "Filter feed v2"}
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "notes.txt", "content_text": "hello"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")

        all_feed = self.http.get("/api/notifications").json()
        kinds = {row["kind"] for row in all_feed}
        assert "status_changed" in kinds
        assert "task_updated" in kinds
        assert "artifact_added" in kinds

        filtered = self.http.get(
            "/api/notifications",
            params=[("kind", "status_changed"), ("kind", "artifact_added"), ("sort", "oldest")],
        ).json()
        assert [row["kind"] for row in filtered] == ["status_changed", "artifact_added"]

        newest = self.http.get(
            "/api/notifications",
            params=[("kind", "status_changed"), ("kind", "artifact_added"), ("sort", "newest")],
        ).json()
        assert [row["kind"] for row in newest] == ["artifact_added", "status_changed"]

        assert (
            self.http.get(
                "/api/notifications/unread-count",
                params=[("kind", "status_changed")],
            ).json()["count"]
            == 1
        )

        assert (
            self.http.request(
                "POST",
                "/api/notifications/read-all",
                params=[("kind", "status_changed")],
            ).json()["count"]
            == 0
        )
        assert (
            self.http.get(
                "/api/notifications/unread-count",
                params=[("kind", "status_changed")],
            ).json()["count"]
            == 0
        )
        assert (
            self.http.get(
                "/api/notifications/unread-count",
                params=[("kind", "artifact_added")],
            ).json()["count"]
            == 1
        )

        empty = self.http.get("/api/notifications", params=[("kind", "")]).json()
        assert empty == []

    def test_task_update_and_claim_notifications(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Lease watch"}, expect_status=201
        ).json()["id"]
        alex = self._user_without_membership("alex@example.com", "Alex", "password123")
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.post("/api/notifications/read-all")
        self.http.put(f"/api/tasks/{task_id}/watch")

        self.logout()
        self.login(email=self.default_email)
        raw, _ = self.mint_api_token(user_id=owner["id"], name="demo-api")
        self.http.post(
            f"/api/tasks/{task_id}/claim",
            headers=self.bearer(raw),
            json={"lease_seconds": 60},
        )
        self.http.post(f"/api/tasks/{task_id}/release", headers=self.bearer(raw))

        self.logout()
        self.login(email="alex@example.com", password="password123")
        kinds = [row["kind"] for row in self.http.get("/api/notifications?unread_only=true").json()]
        assert "claimed" in kinds
        assert "released" in kinds