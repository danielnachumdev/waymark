from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.db import database
from waymark.models import PasswordResetToken
from waymark.security import api_token_hasher


class TestPasswordReset(ApiTestCase):
    def test_admin_can_mint_member_cannot(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        member = self.create_member()

        created = self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=201,
        ).json()
        assert created["token"]
        assert created["user_id"] == member.id
        assert created["reset_path"].startswith("/reset-password?token=")

        self.logout()
        self.login(email="alex@example.com", password=self.member_password)
        self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=403,
        )

    def test_reset_happy_path_and_consumed(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        member = self.create_member()
        old_password = self.member_password
        new_password = "NewSecurePass99"

        minted = self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=201,
        ).json()
        token = minted["token"]

        preview = self.http.get(f"/api/auth/password-reset/{token}").json()
        assert preview["valid"] is True
        assert preview["email"] == "alex@example.com"

        self.logout()
        user = self.http.post(
            "/api/auth/password-reset",
            json={"token": token, "password": new_password},
        ).json()
        assert user["email"] == "alex@example.com"
        self.http.get("/api/auth/me")

        self.http.post(
            "/api/auth/password-reset",
            json={"token": token, "password": "AnotherPass12"},
            expect_status=410,
        )

        self.logout()
        self.http.post(
            "/api/auth/login",
            json={"email": "alex@example.com", "password": old_password},
            expect_status=401,
        )
        self.login(email="alex@example.com", password=new_password)

    def test_unknown_expired_and_weak_password(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        member = self.create_member()
        minted = self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=201,
        ).json()
        token = minted["token"]

        self.http.get("/api/auth/password-reset/not-a-real-token", expect_status=404)

        self.logout()
        self.http.post(
            "/api/auth/password-reset",
            json={"token": token, "password": "short"},
            expect_status=422,
        )
        self.http.post(
            "/api/auth/password-reset",
            json={"token": token, "password": "abcdefghijkl"},
            expect_status=400,
        )

        self.login(email=self.default_email)
        db = database.SessionLocal()
        try:
            row = db.scalar(
                select(PasswordResetToken).where(
                    PasswordResetToken.token_hash == api_token_hasher.hash(token)
                )
            )
            assert row is not None
            row.expires_at = datetime.now(UTC) - timedelta(hours=1)
            db.commit()
        finally:
            db.close()

        self.http.get(f"/api/auth/password-reset/{token}", expect_status=410)

    def test_remint_invalidates_prior_token(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        member = self.create_member()

        first = self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=201,
        ).json()
        second = self.http.post(
            f"/api/admin/users/{member.id}/password-reset",
            expect_status=201,
        ).json()
        assert first["token"] != second["token"]

        self.http.get(
            f"/api/auth/password-reset/{first['token']}",
            expect_status=404,
        )
        preview = self.http.get(
            f"/api/auth/password-reset/{second['token']}"
        ).json()
        assert preview["valid"] is True

    def test_mint_unknown_user_404(self, tmp_path, monkeypatch) -> None:
        self.boot_owner(tmp_path, monkeypatch)
        self.http.post(
            "/api/admin/users/999999/password-reset",
            expect_status=404,
        )
