"""Regression suite: user isolation, share roles, and token/webhook scope.

Dummy users only (ops@example.com / other@example.com). Encodes failure modes
for private tasks (404 when the caller has global perms but no access),
viewer/editor shares, and owner-scoped token/webhook management.
"""

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.db import database
from waymark.models import Membership, Notification, Role, User
from waymark.security import password_hasher


class TestAuthzIsolation(ApiTestCase):
    OTHER = "other@example.com"
    OTHER_PASSWORD = "password1234"

    def _create_user(self, email: str, display_name: str) -> User:
        session = database.session()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(self.OTHER_PASSWORD),
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            session.expunge(user)
            return user
        finally:
            session.close()

    def _grant_global_role(self, user_id: int, role_name: str) -> None:
        session = database.session()
        try:
            role = session.scalar(select(Role).where(Role.name == role_name))
            assert role is not None
            session.add(
                Membership(
                    user_id=user_id,
                    role_id=role.id,
                    scope_type="global",
                    scope_task_id=None,
                )
            )
            session.commit()
        finally:
            session.close()

    def _create_task(self, title: str = "Private task") -> str:
        return self.http.post(
            "/api/tasks", json={"title": title, "priority": 2}, expect_status=201
        ).json()["id"]

    def _share(
        self,
        task_id: str,
        email: str,
        role: str,
        *,
        owner_user_id: int | None = None,
        contact: User | None = None,
    ) -> dict:
        if owner_user_id is not None and contact is not None:
            self.link_as_collaborator(owner_user_id=owner_user_id, contact=contact)
        return self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": email, "role": role},
            expect_status=201,
        ).json()

    def _setup_ops_and_other_owner(self) -> tuple[dict, User, str]:
        ops = self.bootstrap_owner()
        other = self._create_user(self.OTHER, "Other")
        self._grant_global_role(other.id, "owner")
        task_id = self._create_task("Ops private")
        return ops, other, task_id

    def test_stranger_without_membership_gets_403(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        task_id = self._create_task()
        self._create_user(self.OTHER, "Other")

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        self.http.get("/api/tasks", expect_status=403)
        self.http.get(f"/api/tasks/{task_id}", expect_status=403)
        self.http.get(f"/api/tasks/{task_id}/export", expect_status=403)
        self.http.post(f"/api/tasks/{task_id}/claim", expect_status=403)
        self.http.get(f"/api/tasks/{task_id}/artifacts", expect_status=403)

    def test_peer_owner_cannot_read_write_export_claim_private_task(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        _ops, other, task_id = self._setup_ops_and_other_owner()
        artifact_id = self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Secret", "content_text": "classified"},
            expect_status=201,
        ).json()["id"]

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        assert self.http.get("/api/tasks").json() == []
        assert self.http.get("/api/tasks/inbox").json() == []
        self.http.get(f"/api/tasks/{task_id}", expect_status=404)
        self.http.patch(
            f"/api/tasks/{task_id}", json={"title": "Hijacked"}, expect_status=404
        )
        self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}, expect_status=404
        )
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Nope"},
            expect_status=404,
        )
        self.http.get(f"/api/tasks/{task_id}/export", expect_status=404)
        self.http.post(f"/api/tasks/{task_id}/claim", expect_status=404)
        self.http.get(f"/api/tasks/{task_id}/artifacts", expect_status=404)
        self.http.get(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}", expect_status=404
        )
        self.http.get(
            f"/api/tasks/{task_id}/artifacts/{artifact_id}/content",
            expect_status=404,
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "Leak", "content_text": "x"},
            expect_status=404,
        )
        self.http.put(f"/api/tasks/{task_id}/watch", expect_status=404)
        self.http.get(f"/api/tasks/{task_id}/watch", expect_status=404)
        self.http.get(f"/api/tasks/{task_id}/shares", expect_status=404)
        self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [task_id], "status": "on_hold"},
            expect_status=404,
        )

        raw, _ = self.mint_api_token(user_id=other.id, name="other-agent")
        self.client.cookies.clear()
        self.http.post(
            f"/api/tasks/{task_id}/claim", headers=self.bearer(raw), expect_status=404
        )

    def test_viewer_share_read_ok_write_denied(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        ops = self.bootstrap_owner()
        task_id = self._create_task("Shared read-only")
        other = self._create_user(self.OTHER, "Other")
        self._share(
            task_id,
            self.OTHER,
            "viewer",
            owner_user_id=ops["id"],
            contact=other,
        )

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        listed = self.http.get("/api/tasks").json()
        assert [t["id"] for t in listed] == [task_id]
        self.http.get(f"/api/tasks/{task_id}")
        self.http.get(f"/api/tasks/{task_id}/export")
        self.http.get(f"/api/tasks/{task_id}/artifacts")

        self.http.patch(
            f"/api/tasks/{task_id}", json={"title": "Nope"}, expect_status=403
        )
        self.http.post(
            f"/api/tasks/{task_id}/status", json={"status": "done"}, expect_status=403
        )
        self.http.post(
            f"/api/tasks/{task_id}/comments",
            json={"body": "Nope"},
            expect_status=403,
        )
        self.http.post(
            f"/api/tasks/{task_id}/artifacts",
            json={"kind": "text", "title": "x", "content_text": "y"},
            expect_status=403,
        )
        self.http.post(f"/api/tasks/{task_id}/claim", expect_status=403)
        self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [task_id], "priority": 1},
            expect_status=403,
        )
        share_res = self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": self.default_email, "role": "viewer"},
            expect_status=None,
        )
        assert share_res.status in {403, 404}

    def test_editor_share_write_ok_within_share_rules(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        ops = self.bootstrap_owner()
        shared_id = self._create_task("Shared editable")
        private_id = self._create_task("Still private")
        other = self._create_user(self.OTHER, "Other")
        self._share(
            shared_id,
            self.OTHER,
            "editor",
            owner_user_id=ops["id"],
            contact=other,
        )

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        self.http.get(f"/api/tasks/{shared_id}")
        updated = self.http.patch(
            f"/api/tasks/{shared_id}", json={"title": "Edited by other"}
        ).json()
        assert updated["title"] == "Edited by other"
        self.http.post(
            f"/api/tasks/{shared_id}/status", json={"status": "on_hold"}
        )
        self.http.post(
            f"/api/tasks/{shared_id}/comments",
            json={"body": "Looking good"},
            expect_status=201,
        )
        self.http.post(
            f"/api/tasks/{shared_id}/artifacts",
            json={"kind": "text", "title": "Note", "content_text": "ok"},
            expect_status=201,
        )
        self.http.put(f"/api/tasks/{shared_id}/watch")

        self.http.get(f"/api/tasks/{private_id}", expect_status=404)
        self.http.patch(
            f"/api/tasks/{private_id}", json={"title": "Steal"}, expect_status=404
        )
        self.http.get(f"/api/tasks/{private_id}/export", expect_status=404)
        self.http.post(
            "/api/tasks/bulk",
            json={"task_ids": [shared_id, private_id], "status": "done"},
            expect_status=404,
        )
        self.http.post(
            f"/api/tasks/{shared_id}/shares",
            json={"email": self.default_email, "role": "viewer"},
            expect_status=400,
        )

    def test_api_token_downscope_and_cross_user(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        ops, other, _task_id = self._setup_ops_and_other_owner()

        roles = self.http.get("/api/tokens/roles").json()
        agent_role_id = next(r["id"] for r in roles if r["name"] == "agent_worker")
        minted = self.http.post(
            "/api/tokens",
            json={"name": "ops-agent", "role_id": agent_role_id},
            expect_status=201,
        ).json()
        raw = minted["token"]
        ops_token_id = minted["id"]

        self.client.cookies.clear()
        self.http.get("/api/tokens", headers=self.bearer(raw), expect_status=403)
        self.http.get("/api/webhooks", headers=self.bearer(raw), expect_status=403)
        me = self.http.get("/api/auth/me", headers=self.bearer(raw)).json()
        assert me["email"] == self.default_email
        self.http.get("/api/tasks", headers=self.bearer(raw))

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        assert self.http.get("/api/tokens").json() == []
        self.http.post(f"/api/tokens/{ops_token_id}/revoke", expect_status=404)

        other_mint = self.http.post(
            "/api/tokens", json={"name": "other-full"}, expect_status=201
        ).json()
        other_token_id = other_mint["id"]

        self.login(email=self.default_email)
        self.http.post(f"/api/tokens/{other_token_id}/revoke", expect_status=404)
        assert ops["id"] != other.id

    def test_webhook_management_scoped_to_owner(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self._setup_ops_and_other_owner()
        wid = self.http.post(
            "/api/webhooks",
            json={
                "name": "Ops hook",
                "url": "https://hooks.example.com/ops",
                "event_types": ["status_changed"],
            },
            expect_status=201,
        ).json()["id"]

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        assert self.http.get("/api/webhooks").json() == []
        self.http.patch(
            f"/api/webhooks/{wid}", json={"enabled": False}, expect_status=404
        )
        self.http.delete(f"/api/webhooks/{wid}", expect_status=404)

        own = self.http.post(
            "/api/webhooks",
            json={
                "name": "Other hook",
                "url": "https://hooks.example.com/other",
            },
            expect_status=201,
        )
        listed = self.http.get("/api/webhooks").json()
        assert len(listed) == 1
        assert listed[0]["id"] == own.json()["id"]

    def test_notification_mark_read_scoped_to_owner(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        ops, other, task_id = self._setup_ops_and_other_owner()
        session = database.session()
        try:
            note = Notification(
                user_id=ops["id"],
                task_id=self.internal_task_id(task_id),
                kind="status_changed",
                title="Ops only",
                body="private",
                actor_user_id=ops["id"],
            )
            session.add(note)
            session.commit()
            session.refresh(note)
            note_id = note.id
        finally:
            session.close()

        self.login(email=self.OTHER, password=self.OTHER_PASSWORD)
        assert self.http.get("/api/notifications").json() == []
        self.http.post(f"/api/notifications/{note_id}/read", expect_status=404)
        assert other.id != ops["id"]