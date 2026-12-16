from tests.unit.base import ApiTestCase
from waymark.models import User
from waymark.security import password_hasher


class TestTaskComments(ApiTestCase):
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
    def test_commentor_can_comment_viewer_cannot(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Shared notes"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        blair = self._bare_user(
            email="blair@example.com", display_name="Blair", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.link_as_collaborator(owner_user_id=owner["id"], contact=blair)

        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blair@example.com", "role": "viewer"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        created = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Hello from commentor"},
            expect_status=201,
        )
        assert created.json()["body"] == "Hello from commentor"
        assert created.json()["id"] > 0
        assert created.json()["can_edit"] is True

        assert len(self.http.get(f"/api/tasks/{task_id}/comments").json()) == 1

        self.logout()
        self.login(email="blair@example.com", password="password123")
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "viewer should fail"},
            expect_status=403,
        )
        self.http.get(f"/api/tasks/{task_id}/comments")

    def test_editor_can_comment_and_author_edit_delete(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Edit thread"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        comment_id = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "First draft"},
            expect_status=201,
        ).json()["id"]

        patched = self.http.patch(
            f"/api/tasks/{task_id}/comments/{comment_id}",
            json={"body": "Second draft"},
        )
        assert patched.json()["body"] == "Second draft"

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.http.patch(
            f"/api/tasks/{task_id}/comments/{comment_id}",
            json={"body": "Nope"},
            expect_status=403,
        )
        self.http.delete(
            f"/api/tasks/{task_id}/comments/{comment_id}", expect_status=403
        )

        self.logout()
        self.login(email="alex@example.com", password="password123")
        self.http.delete(
            f"/api/tasks/{task_id}/comments/{comment_id}", expect_status=204
        )
        assert self.http.get(f"/api/tasks/{task_id}/comments").json() == []

    def test_comment_ref_validation_and_mentions(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Refs"}, expect_status=201
        ).json()["id"]
        other_id = self.http.post(
            "/api/tasks", json={"title": "Other"}, expect_status=201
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
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hi"},
            expect_status=201,
        ).json()["id"]

        first_id = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Anchor comment"},
            expect_status=201,
        ).json()["id"]

        body = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={
                "body": (
                    f"Hey @alex@example.com see #{other_id} "
                    f"and &{artifact_id} plus ~{first_id}"
                )
            },
            expect_status=201,
        ).json()
        assert alex.id in body["mentioned_user_ids"]
        kinds = {ref["kind"] for ref in body["refs"]}
        assert kinds == {"user", "task", "artifact", "comment"}

        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Missing &999999"},
            expect_status=400,
        )

        emails = {row["email"] for row in self.http.get(
            f"/api/tasks/{task_id}/mentionables"
        ).json()}
        assert self.default_email not in emails
        assert "alex@example.com" in emails

    def test_shared_viewer_sees_private_task_ref_chip(
        self, tmp_path, monkeypatch
    ) -> None:
        """Author can mention a private task; sharee gets scrubbed accessible=false."""
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        shared_id = self.http.post(
            "/api/tasks", json={"title": "Shared board"}, expect_status=201
        ).json()["id"]
        private_id = self.http.post(
            "/api/tasks", json={"title": "Owner-only secret"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )

        owner_refs = self.http.post(
            f"/api/tasks/{shared_id}/comments",
            json={"body": f"See private #{private_id}"},
            expect_status=201,
        ).json()["refs"]
        assert len(owner_refs) == 1
        assert owner_refs[0]["kind"] == "task"
        assert owner_refs[0]["task_id"] == private_id
        assert owner_refs[0].get("accessible") is True
        assert owner_refs[0]["title"] == "Owner-only secret"

        self.logout()
        self.login(email="alex@example.com", password="password123")
        sharee_refs = self.http.get(f"/api/tasks/{shared_id}/comments").json()[0][
            "refs"
        ]
        assert len(sharee_refs) == 1
        assert sharee_refs[0]["kind"] == "task"
        assert sharee_refs[0].get("accessible") is False
        assert "task_id" not in sharee_refs[0]
        assert "title" not in sharee_refs[0]
        assert "number" not in sharee_refs[0]

    def test_share_commentor_role_roundtrip(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Role"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        share = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        assert share.json()["role"] == "commentor"
        assert self.http.get(f"/api/tasks/{task_id}/shares").json()[0]["role"] == "commentor"

    def test_mention_collaborator_not_on_task_is_rejected(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Solo board"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)

        mentionables = self.http.get(f"/api/tasks/{task_id}/mentionables").json()
        assert not any(r["user_id"] == alex.id for r in mentionables)

        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "FYI @alex@example.com"},
            expect_status=400,
        )
        assert self.http.get(f"/api/tasks/{task_id}/shares").json() == []