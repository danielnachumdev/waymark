"""Composable API test base (raft-style unit base + shared HttpClient)."""

import secrets
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.shared.http import HttpClient
from tests.unit.base.collaborator_linker import CollaboratorLinker
from tests.unit.base.invite_creator import InviteCreator
from tests.unit.base.schema_sqlite_template import SchemaSqliteTemplate
from tests.unit.base.session_login import SessionLogin
from waymark.db import database
from waymark.main import create_app
from waymark.models import ApiToken, Membership, Role, Task, User
from waymark.security import api_token_hasher, password_hasher


class ApiTestCase:
    """Pytest base: schema-template SQLite boot, auth helpers, HttpClient.

    Prefer ``self.http.get/post/...(expect_status=…)`` after any boot helper.
    For a second session cookie jar use ``self.http_for(other_client)``.
    """

    default_password = "password1234"
    default_email = "ops@example.com"
    default_display_name = "Ops"
    member_password = "SecurePass12"

    client: TestClient
    http: HttpClient

    def boot_client(
        self,
        tmp_path: Path,
        monkeypatch: Any,
        *,
        token_pepper: str = "test-pepper",
        extra_env: dict[str, str] | None = None,
    ) -> TestClient:
        db_path = tmp_path / "test.db"
        self._configure_env(
            tmp_path, monkeypatch, token_pepper=token_pepper, extra_env=extra_env
        )
        self._dispose_engine()
        SchemaSqliteTemplate().materialize(db_path)
        self._rebind_database()
        return self._attach_client(TestClient(create_app()))

    def fresh_client(self) -> TestClient:
        """Another cookie jar against the already-bound DB (does not replace ``self.http``)."""
        return TestClient(create_app())

    def http_for(self, client: TestClient) -> HttpClient:
        return HttpClient(client)

    def login(
        self,
        client: TestClient | HttpClient | None = None,
        *,
        email: str,
        password: str | None = None,
    ) -> None:
        target = client or self.http
        SessionLogin().login(
            target,
            email=email,
            password=password or self.default_password,
        )

    def logout(self, client: TestClient | None = None) -> None:
        target = client or self.client
        self.http_for(target).post("/api/auth/logout", expect_status=204)
        target.cookies.clear()

    def bootstrap_owner(
        self,
        client: TestClient | HttpClient | None = None,
        *,
        email: str | None = None,
        display_name: str | None = None,
        password: str | None = None,
    ) -> dict:
        http = self._as_http(client)
        return http.post(
            "/api/auth/bootstrap",
            json={
                "email": email or self.default_email,
                "display_name": display_name or self.default_display_name,
                "password": password or self.default_password,
            },
        ).json()

    def create_invite(
        self,
        client: TestClient | HttpClient | None = None,
        *,
        email: str | None = None,
        with_collaborator_request: bool = False,
    ) -> dict:
        return InviteCreator().create(
            self._as_http(client),
            email=email,
            with_collaborator_request=with_collaborator_request,
        )

    def invite_and_register(
        self,
        client: TestClient | HttpClient | None = None,
        *,
        email: str,
        display_name: str,
        password: str | None = None,
        owner_email: str | None = None,
        owner_password: str | None = None,
        with_collaborator_request: bool = False,
    ) -> dict:
        """Invite + register a user; leave owner logged in. No collaborator edge unless flagged."""
        http = self._as_http(client)
        raw = http.raw
        invite = InviteCreator().create(
            http,
            email=email,
            with_collaborator_request=with_collaborator_request,
        )
        token = invite["token"]
        raw.post("/api/auth/logout")
        registered = http.post(
            "/api/auth/register",
            json={
                "token": token,
                "email": email,
                "display_name": display_name,
                "password": password or self.member_password,
            },
        )
        raw.post("/api/auth/logout")
        SessionLogin().login(
            http,
            email=owner_email or self.default_email,
            password=owner_password or self.default_password,
        )
        return registered.json()

    def invite_and_register_contact(
        self,
        client: TestClient | HttpClient | None = None,
        *,
        email: str,
        display_name: str,
        password: str | None = None,
        owner_email: str | None = None,
        owner_password: str | None = None,
    ) -> dict:
        """Invite + register and create an accepted collaborator edge with the owner."""
        http = self._as_http(client)
        user = self.invite_and_register(
            http,
            email=email,
            display_name=display_name,
            password=password,
            owner_email=owner_email,
            owner_password=owner_password,
        )
        owner = http.get("/api/auth/me").json()
        other = self.db_user_by_id(user["id"])
        self.link_as_collaborator(owner_user_id=owner["id"], contact=other)
        return user

    def link_as_collaborator(self, *, owner_user_id: int, contact: User) -> None:
        CollaboratorLinker().link(owner_user_id=owner_user_id, contact=contact)

    def mint_api_token(self, *, user_id: int, name: str = "test-agent") -> tuple[str, int]:
        """Insert an API token row; return (raw_token, token_id)."""
        raw = f"dckt_test_{secrets.token_urlsafe(24)}"
        db = database.SessionLocal()
        try:
            role = db.scalar(select(Role).where(Role.name == "agent_worker"))
            assert role is not None
            token = ApiToken(
                user_id=user_id,
                name=name,
                token_hash=api_token_hasher.hash(raw),
                role_id=role.id,
            )
            db.add(token)
            db.commit()
            db.refresh(token)
            return raw, token.id
        finally:
            db.close()

    @staticmethod
    def bearer(raw_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {raw_token}"}

    def create_member(
        self,
        *,
        email: str = "alex@example.com",
        display_name: str = "Alex",
        password: str | None = None,
    ) -> User:
        db = database.SessionLocal()
        try:
            role = db.scalar(select(Role).where(Role.name == "member"))
            assert role is not None
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hasher.hash(password or self.member_password),
            )
            db.add(user)
            db.flush()
            db.add(
                Membership(
                    user_id=user.id,
                    role_id=role.id,
                    scope_type="global",
                    scope_task_id=None,
                )
            )
            db.commit()
            db.refresh(user)
            db.expunge(user)
            return user
        finally:
            db.close()

    @staticmethod
    def db_user_by_id(user_id: int) -> User:
        db = database.SessionLocal()
        try:
            user = db.get(User, user_id)
            assert user is not None
            db.expunge(user)
            return user
        finally:
            db.close()

    @staticmethod
    def task_by_public_id(public_id: str) -> Task:
        db = database.SessionLocal()
        try:
            task = db.scalar(select(Task).where(Task.public_id == public_id))
            assert task is not None
            db.expunge(task)
            return task
        finally:
            db.close()

    def internal_task_id(self, public_id: str) -> int:
        return self.task_by_public_id(public_id).id

    def open_db(self):
        return database.SessionLocal()

    def _as_http(self, client: TestClient | HttpClient | None) -> HttpClient:
        if client is None:
            return self.http
        if isinstance(client, HttpClient):
            return client
        return HttpClient(client)

    def _attach_client(self, client: TestClient) -> TestClient:
        self.client = client
        self.http = HttpClient(client)
        return client

    def _configure_env(
        self,
        tmp_path: Path,
        monkeypatch: Any,
        *,
        token_pepper: str,
        extra_env: dict[str, str] | None,
    ) -> None:
        from waymark.push.vapid_key_store import vapid_key_store

        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
        monkeypatch.setenv("ARTIFACT_STORAGE", "local")
        monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path / "artifacts"))
        monkeypatch.setenv("TOKEN_PEPPER", token_pepper)
        monkeypatch.setenv("VAPID_PUBLIC_KEY", "")
        monkeypatch.setenv("VAPID_PRIVATE_KEY", "")
        vapid_key_store._path_override = tmp_path / "vapid.json"
        vapid_key_store._cached = None
        for key, value in (extra_env or {}).items():
            monkeypatch.setenv(key, value)

    def _dispose_engine(self) -> None:
        database.engine.dispose()

    def _rebind_database(self) -> None:
        from waymark.config import get_settings
        from waymark.push.vapid_key_store import vapid_key_store

        get_settings.cache_clear()
        vapid_key_store._cached = None
        database.rebind()
