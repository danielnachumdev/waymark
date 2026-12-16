from tests.unit.base import ApiTestCase
from waymark.models import User
from waymark.security import password_hasher


class TestTaskDescriptionRefs(ApiTestCase):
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
    def test_description_refs_resolve_on_create_and_update(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        other_id = self.http.post(
            "/api/tasks", json={"title": "Other"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)

        body = self.http.post(
            "/api/tasks",
            json={
                "title": "With refs",
                "description": f"See #{other_id}",
            },
            expect_status=201,
        ).json()
        kinds = {ref["kind"] for ref in body["description_refs"]}
        assert kinds == {"task"}
        assert any(ref.get("task_id") == other_id for ref in body["description_refs"])

        task_id = body["id"]
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "hi"},
            expect_status=201,
        ).json()["id"]
        comment_id = self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Anchor"},
            expect_status=201,
        ).json()["id"]

        updated = self.http.patch(
            f"/api/tasks/{task_id}",
            json={
                "description": (
                    f"Hey @alex@example.com see #{other_id} "
                    f"and &{artifact_id} plus ~{comment_id}"
                )
            },
        )
        refs = updated.json()["description_refs"]
        assert {ref["kind"] for ref in refs} == {"user", "task", "artifact", "comment"}

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert len(detail["task"]["description_refs"]) == 4

        self.http.patch(
            f"/api/tasks/{task_id}",
            json={"description": "Missing &999999"},
            expect_status=400,
        )

    def test_description_private_task_ref_scrubbed_for_sharee(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()
        shared_id = self.http.post(
            "/api/tasks", json={"title": "Shared"}, expect_status=201
        ).json()["id"]
        private_id = self.http.post(
            "/api/tasks", json={"title": "Secret"}, expect_status=201
        ).json()["id"]
        alex = self._bare_user(
            email="alex@example.com", display_name="Alex", password="password123"
        )
        self.link_as_collaborator(owner_user_id=owner["id"], contact=alex)
        self.http.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )

        owner_refs = self.http.patch(
            f"/api/tasks/{shared_id}",
            json={"description": f"See private #{private_id}"},
        ).json()["description_refs"]
        assert len(owner_refs) == 1
        assert owner_refs[0].get("accessible") is True
        assert owner_refs[0]["title"] == "Secret"

        self.logout()
        self.login(email="alex@example.com", password="password123")
        sharee_refs = self.http.get(f"/api/tasks/{shared_id}").json()["task"][
            "description_refs"
        ]
        assert len(sharee_refs) == 1
        assert sharee_refs[0].get("accessible") is False
        assert "task_id" not in sharee_refs[0]
        assert "title" not in sharee_refs[0]