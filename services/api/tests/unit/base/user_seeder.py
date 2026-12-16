"""DB-side user / membership / collaborator seeding for API tests."""

from dataclasses import dataclass

from sqlalchemy import select

from tests.unit.base.collaborator_linker import CollaboratorLinker
from tests.unit.base.password_hash_cache import PasswordHashCache
from waymark.db import database
from waymark.models import Membership, Role, User


@dataclass(frozen=True)
class SeededUser:
    """Minimal user shape returned by seed helpers (dict-compatible via attributes)."""

    id: int
    email: str
    display_name: str

    def __getitem__(self, key: str):
        return getattr(self, key)


class UserSeeder:
    """Insert users/memberships without HTTP register (keeps suites declarative + fast)."""

    def __init__(self, *, hashes: PasswordHashCache | None = None) -> None:
        self._hashes = hashes or PasswordHashCache()

    def bare(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
    ) -> User:
        """User row only — no global membership (403 on gated routes)."""
        db = database.SessionLocal()
        try:
            user = User(
                email=email,
                display_name=display_name,
                password_hash=self._hashes.hash(password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            db.expunge(user)
            return user
        finally:
            db.close()

    def member(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        role_name: str = "member",
    ) -> User:
        db = database.SessionLocal()
        try:
            role = db.scalar(select(Role).where(Role.name == role_name))
            assert role is not None
            user = User(
                email=email,
                display_name=display_name,
                password_hash=self._hashes.hash(password),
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

    def collaborator(
        self,
        *,
        owner_user_id: int,
        email: str,
        display_name: str,
        password: str,
        role_name: str = "member",
    ) -> SeededUser:
        """Member with an accepted collaborator edge to the owner."""
        user = self.member(
            email=email,
            display_name=display_name,
            password=password,
            role_name=role_name,
        )
        CollaboratorLinker().link(owner_user_id=owner_user_id, contact=user)
        return SeededUser(id=user.id, email=user.email, display_name=user.display_name)
