"""Composable API test base (raft-style unit base + shared HttpClient)."""

import secrets
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.shared.http import HttpClient
from tests.unit.base.collaborator_linker import CollaboratorLinker
from tests.unit.base.invite_creator import InviteCreator
from tests.unit.base.password_hash_cache import PasswordHashCache
from tests.unit.base.schema_sqlite_template import SchemaSqliteTemplate
from tests.unit.base.session_login import SessionLogin
from tests.unit.base.user_seeder import SeededUser, UserSeeder
from waymark.db import database
from waymark.main import create_app
from waymark.models import ApiToken, Role, Task, User
from waymark.security import api_token_hasher


class ApiTestCase:
    """Pytest base: schema-template SQLite boot, auth helpers, HttpClient.

    Prefer declarative boots (`boot_owner`, `seed_collaborator`, `create_task`)
    and ``self.http.get/post/...(expect_status=…)``. Second cookie jar:
    ``self.http_for(self.fresh_client())``.
    """

    default_password = "password1234"
    default_email = "ops@example.com"
    default_display_name = "Ops"
    member_password = "SecurePass12"
    peer_password = "password123"

    client: TestClient
    http: HttpClient
    owner: dict

    _hashes = PasswordHashCache()
    _users = UserSeeder(hashes=_hashes)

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

    def boot_owner(
        self,
        tmp_path: Path,
        monkeypatch: Any,
        *,
        email: str | None = None,
        display_name: str | None = None,
        password: str | None = None,
        token_pepper: str = "test-pepper",
        extra_env: dict[str, str] | None = None,
    ) -> dict:
        """Boot schema + bootstrap owner; sets ``self.owner`` and leaves owner logged in."""
        self.boot_client(
            tmp_path, monkeypatch, token_pepper=token_pepper, extra_env=extra_env
        )
        self.owner = self.bootstrap_owner(
            email=email, display_name=display_name, password=password
        )
        return self.owner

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

    def login_as(self, email: str, *, password: str | None = None) -> None:
        """Logout current jar and login as ``email``."""
        self.logout()
        self.login(email=email, password=password)

    def login_as_owner(self) -> None:
        self.login_as(self.default_email, password=self.default_password)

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
        owner = http.post(
            "/api/auth/bootstrap",
            json={
                "email": email or self.default_email,
                "display_name": display_name or self.default_display_name,
                "password": password or self.default_password,
            },
        ).json()
        self.owner = owner
        return owner

    def create_task(
        self,
        title: str = "Demo task",
        *,
        priority: int = 2,
        expect_status: int = 201,
        **fields: Any,
    ) -> str:
        """POST /api/tasks; return public task id."""
        payload = {"title": title, "priority": priority, **fields}
        return self.http.post(
            "/api/tasks", json=payload, expect_status=expect_status
        ).json()["id"]

    def share_task(
        self,
        task_id: str,
        *,
        email: str,
        role: str = "viewer",
        expect_status: int = 201,
    ) -> dict:
        return self.http.post(
            f"/api/tasks/{task_id}/shares",
            json={"email": email, "role": role},
            expect_status=expect_status,
        ).json()

    def prepare_shared_task(
        self,
        tmp_path: Path,
        monkeypatch: Any,
        *,
        title: str = "Shared board",
        peer_email: str = "alex@example.com",
        peer_name: str = "Alex",
        peer_password: str | None = None,
        role: str = "viewer",
    ) -> tuple[dict, SeededUser, str, dict]:
        """Boot owner, create task, seed collaborator, share — returns owner, peer, task_id, share."""
        owner = self.boot_owner(tmp_path, monkeypatch)
        task_id = self.create_task(title)
        password = peer_password or self.default_password
        peer = self.seed_collaborator(
            email=peer_email,
            display_name=peer_name,
            password=password,
            owner_user_id=owner["id"],
        )
        share = self.share_task(task_id, email=peer_email, role=role)
        return owner, peer, task_id, share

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
        """Invite + register via HTTP (tests invite flow). Prefer ``seed_collaborator`` otherwise."""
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
        """HTTP invite path + collaborator edge. Prefer ``seed_collaborator`` for speed."""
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

    def seed_collaborator(
        self,
        *,
        email: str,
        display_name: str,
        password: str | None = None,
        owner_user_id: int | None = None,
    ) -> SeededUser:
        """DB-seed member + accepted collaborator edge (fast path for share/mention setups)."""
        owner_id = owner_user_id
        if owner_id is None and getattr(self, "owner", None):
            owner_id = self.owner["id"]
        if owner_id is None:
            owner_id = self.http.get("/api/auth/me").json()["id"]
        return self._users.collaborator(
            owner_user_id=owner_id,
            email=email,
            display_name=display_name,
            password=password or self.member_password,
        )

    def create_bare_user(
        self,
        *,
        email: str,
        display_name: str,
        password: str | None = None,
    ) -> User:
        return self._users.bare(
            email=email,
            display_name=display_name,
            password=password or self.peer_password,
        )

    def create_member(
        self,
        *,
        email: str = "alex@example.com",
        display_name: str = "Alex",
        password: str | None = None,
        role_name: str = "member",
    ) -> User:
        return self._users.member(
            email=email,
            display_name=display_name,
            password=password or self.member_password,
            role_name=role_name,
        )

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
