from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.models import Membership, Notification, Role, Task


class TestTaskSharing(ApiTestCase):
    def test_share_task_grants_read_and_list(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        created = self.http.post(
            "/api/tasks", json={"title": "Shared board", "priority": 2}, expect_status=201
        )
        task_id = created.json()["id"]
        assert created.json()["shared"] is False

        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )

        share = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )
        assert share.json()["email"] == "alex@example.com"
        assert share.json()["role"] == "viewer"
        membership_id = share.json()["id"]

        assert len(self.http.get(f"/api/tasks/{task_id}/shares").json()) == 1

        owner_row = next(
            t
            for t in self.http.get("/api/tasks?roots_only=true").json()
            if t["id"] == task_id
        )
        assert owner_row["shared"] is True
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["shared"] is True

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)

        listed = self.http.get("/api/tasks?roots_only=true").json()
        assert [t["id"] for t in listed] == [task_id]
        assert listed[0]["shared"] is True

        detail = self.http.get(f"/api/tasks/{task_id}").json()
        assert detail["task"]["title"] == "Shared board"
        assert detail["task"]["shared"] is True

        denied = self.http.patch(
            f"/api/tasks/{task_id}", json={"title": "Nope"}, expect_status=None
        )
        assert denied.status in {403, 404}

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.http.delete(
            f"/api/tasks/{task_id}/shares/{membership_id}", expect_status=204
        )
        assert self.http.get(f"/api/tasks/{task_id}").json()["task"]["shared"] is False

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        gone = self.http.get(f"/api/tasks/{task_id}", expect_status=None)
        assert gone.status in {403, 404}

    def test_share_editor_can_write(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Edit me"}, expect_status=201
        ).json()["id"]
        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )

        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)

        updated = self.http.patch(
            f"/api/tasks/{task_id}", json={"title": "Edited by Alex"}
        )
        assert updated.json()["title"] == "Edited by Alex"

        self.http.post(f"/api/tasks/{task_id}/status", json={"status": "done"})

    def test_share_editor_can_share_and_unshare_collaborators(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Team board"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )
        blake = self.invite_and_register_contact(
            email="blake@example.com",
            display_name="Blake",
            password=self.default_password,
        )
        self.link_as_collaborator(
            owner_user_id=alex["id"], contact=self.db_user_by_id(blake["id"])
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "editor"},
            expect_status=201,
        )
        blake_mid = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blake@example.com", "role": "viewer"},
            expect_status=201,
        ).json()["id"]

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        upgraded = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blake@example.com", "role": "commentor"},
            expect_status=201,
        )
        assert upgraded.json()["role"] == "commentor"

        self.http.delete(f"/api/tasks/{task_id}/shares/{blake_mid}", expect_status=204)

    def test_share_requires_collaborator_and_write_access(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Solo"}, expect_status=201
        ).json()["id"]

        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "nobody@example.com", "role": "viewer"},
            expect_status=404,
        )

        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": self.default_email, "role": "viewer"},
            expect_status=400,
        )

        self.create_member(
            email="stranger@example.com",
            display_name="Stranger",
            password=self.default_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "stranger@example.com", "role": "viewer"},
            expect_status=403,
        )

        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )
        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        forbidden = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": self.default_email, "role": "viewer"},
            expect_status=None,
        )
        assert forbidden.status in {403, 404}

    def test_share_commentor_cannot_manage_shares(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Comment only"}, expect_status=201
        ).json()["id"]
        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )
        self.invite_and_register_contact(
            email="blake@example.com",
            display_name="Blake",
            password=self.default_password,
        )
        self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "commentor"},
            expect_status=201,
        )
        blake_mid = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blake@example.com", "role": "viewer"},
            expect_status=201,
        ).json()["id"]

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        denied_create = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "blake@example.com", "role": "editor"},
            expect_status=None,
        )
        assert denied_create.status in {403, 404}
        denied_delete = self.http.delete(
            f"/api/tasks/{task_id}/shares/{blake_mid}", expect_status=None
        )
        assert denied_delete.status in {403, 404}

    def test_share_notifies_sharee_not_actor(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Notify board"}, expect_status=201
        ).json()["id"]
        alex = self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )

        membership_id = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        ).json()["id"]

        owner_kinds = {n["kind"] for n in self.http.get("/api/notifications").json()}
        assert "shared" not in owner_kinds

        self.logout()
        self.login(email="alex@example.com", password=self.default_password)
        shared_notes = [
            n for n in self.http.get("/api/notifications").json() if n["kind"] == "shared"
        ]
        assert len(shared_notes) == 1
        note = shared_notes[0]
        assert note["task_id"] == task_id
        assert note["user_id"] == alex["id"]
        assert note["read_at"] is None
        assert "Notify board" in note["title"]

        self.logout()
        self.login(email=self.default_email, password=self.default_password)
        self.http.delete(
            f"/api/tasks/{task_id}/shares/{membership_id}", expect_status=204
        )

        db = self.open_db()
        try:
            kinds = list(
                db.scalars(
                    select(Notification.kind).where(Notification.user_id == alex["id"])
                ).all()
            )
        finally:
            db.close()
        assert kinds == ["shared"]

    def test_share_upserts_role(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self.http.post(
            "/api/tasks", json={"title": "Role flip"}, expect_status=201
        ).json()["id"]
        self.invite_and_register_contact(
            email="alex@example.com",
            display_name="Alex",
            password=self.default_password,
        )

        first = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": "alex@example.com", "role": "viewer"},
            expect_status=201,
        )
        mid = first.json()["id"]

        second = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"user_id": first.json()["user_id"], "role": "editor"},
            expect_status=201,
        )
        assert second.json()["id"] == mid
        assert second.json()["role"] == "editor"

        db = self.open_db()
        try:
            internal_id = db.scalar(select(Task.id).where(Task.public_id == task_id))
            assert internal_id is not None
            count = len(
                db.scalars(
                    select(Membership).where(
                        Membership.scope_type == "task",
                        Membership.scope_task_id == internal_id,
                    )
                ).all()
            )
            assert count == 1
            role = db.scalar(select(Role).where(Role.name == "editor"))
            assert role is not None
            membership = db.get(Membership, mid)
            assert membership is not None
            assert membership.role_id == role.id
        finally:
            db.close()