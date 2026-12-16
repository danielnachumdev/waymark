from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.db import database
from waymark.models import RegistrationInvite
from waymark.security import api_token_hasher


class TestRegistrationInvites(ApiTestCase):
    def test_owner_can_create_list_and_member_cannot(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()

        status = self.http.get("/api/auth/status").json()
        assert "users:admin" in status["permissions"]

        body = self.http.post("/api/invites", json={}, expect_status=201).json()
        assert body["token"]
        assert body["register_path"].startswith("/register?token=")
        assert body["email"] is None

        listed = self.http.get("/api/invites").json()
        assert len(listed) == 1
        assert "token" not in listed[0]

        self.logout()
        self.create_member()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.post("/api/invites", json={}, expect_status=403)

    def test_register_happy_path_notifies_owner_and_enables_share(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        owner = self.bootstrap_owner()

        invite = self.http.post(
            "/api/invites", json={"email": "invitee@example.com"}, expect_status=201
        ).json()
        token = invite["token"]

        preview = self.http.get(f"/api/auth/invites/{token}").json()
        assert preview["email_bound"] is True
        assert preview["email"] == "invitee@example.com"

        self.logout()
        registered = self.http.post(
            "/api/auth/register",
            json={
                "token": token,
                "email": "invitee@example.com",
                "display_name": "Invitee",
                "password": self.member_password,
            },
        ).json()
        assert registered["email"] == "invitee@example.com"
        invitee_id = registered["id"]

        self.http.get("/api/auth/me")

        self.http.post(
            "/api/auth/register",
            json={
                "token": token,
                "email": "other@example.com",
                "display_name": "Other",
                "password": self.member_password,
            },
            expect_status=410,
        )

        self.logout()
        self.login(email=self.default_email)
        notes = self.http.get("/api/notifications").json()
        kinds = [n["kind"] for n in notes]
        assert "invite_accepted" in kinds

        task = self.http.post(
            "/api/tasks", json={"title": "Shared work"}, expect_status=201
        ).json()
        self.http.post(
            f"/api/tasks/{task['id']}/shares",
            json={"email": "invitee@example.com", "role": "editor"},
            expect_status=403,
        )

        self.link_as_collaborator(
            owner_user_id=owner["id"], contact=self.db_user_by_id(invitee_id)
        )
        shared = self.http.post(
            f"/api/tasks/{task['id']}/shares",
            json={"email": "invitee@example.com", "role": "editor"},
            expect_status=201,
        ).json()
        assert shared["email"] == "invitee@example.com"
        assert any(n["user_id"] == owner["id"] for n in notes)

    def test_register_rejects_weak_password_collision_and_email_mismatch(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        invite = self.http.post(
            "/api/invites", json={"email": "bound@example.com"}, expect_status=201
        ).json()
        token = invite["token"]
        open_invite = self.http.post("/api/invites", json={}, expect_status=201).json()
        self.logout()

        self.http.post(
            "/api/auth/register",
            json={
                "token": open_invite["token"],
                "email": "newbie@example.com",
                "display_name": "New",
                "password": "short",
            },
            expect_status=422,
        )

        self.http.post(
            "/api/auth/register",
            json={
                "token": open_invite["token"],
                "email": "newbie@example.com",
                "display_name": "New",
                "password": "abcdefghijkl",
            },
            expect_status=400,
        )

        self.http.post(
            "/api/auth/register",
            json={
                "token": token,
                "email": "wrong@example.com",
                "display_name": "Wrong",
                "password": self.member_password,
            },
            expect_status=400,
        )

        self.http.post(
            "/api/auth/register",
            json={
                "token": open_invite["token"],
                "email": self.default_email,
                "display_name": "Dup",
                "password": self.member_password,
            },
            expect_status=409,
        )

    def test_expired_invite_and_revoke(self, tmp_path, monkeypatch) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        created = self.http.post("/api/invites", json={}, expect_status=201).json()
        token = created["token"]

        db = database.SessionLocal()
        try:
            row = db.scalar(
                select(RegistrationInvite).where(
                    RegistrationInvite.token_hash == api_token_hasher.hash(token)
                )
            )
            assert row is not None
            row.expires_at = datetime.now(UTC) - timedelta(hours=1)
            db.commit()
        finally:
            db.close()

        self.http.get(f"/api/auth/invites/{token}", expect_status=410)

        fresh = self.http.post("/api/invites", json={}, expect_status=201).json()
        self.http.delete(f"/api/invites/{fresh['id']}", expect_status=204)
        self.http.get(f"/api/auth/invites/{fresh['token']}", expect_status=404)

        usable = self.http.post("/api/invites", json={}, expect_status=201).json()
        self.logout()
        self.http.post(
            "/api/auth/register",
            json={
                "token": usable["token"],
                "email": "done@example.com",
                "display_name": "Done",
                "password": self.member_password,
            },
        )
        self.login(email=self.default_email)
        self.http.delete(f"/api/invites/{usable['id']}", expect_status=409)