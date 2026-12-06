from sqlalchemy import func, select
from sqlalchemy.orm import Session

from waymark.auth.rbac import RbacGateway
from waymark.models import (
    ApiToken,
    Membership,
    Permission,
    Role,
    RolePermission,
    Task,
    User,
)


class AdminAccessGateway:
    """Raw queries for admin user, role, and membership management."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._rbac = RbacGateway(db)

    def list_users(self) -> list[User]:
        return list(self._db.scalars(select(User).order_by(User.id.asc())).all())

    def get_user(self, user_id: int) -> User | None:
        return self._db.get(User, user_id)

    def user_by_email(self, email: str) -> User | None:
        return self._db.scalar(select(User).where(User.email == email))

    def add_user(self, user: User) -> User:
        self._db.add(user)
        self._db.flush()
        return user

    def list_permissions(self) -> list[Permission]:
        return list(
            self._db.scalars(select(Permission).order_by(Permission.code.asc())).all()
        )

    def permission_by_code(self, code: str) -> Permission | None:
        return self._db.scalar(select(Permission).where(Permission.code == code))

    def list_roles(self) -> list[Role]:
        return list(self._db.scalars(select(Role).order_by(Role.name.asc())).all())

    def get_role(self, role_id: int) -> Role | None:
        return self._db.get(Role, role_id)

    def role_by_name(self, name: str) -> Role | None:
        return self._db.scalar(select(Role).where(Role.name == name))

    def add_role(self, role: Role) -> Role:
        self._db.add(role)
        self._db.flush()
        return role

    def permission_codes_for_role(self, role_id: int) -> list[str]:
        return sorted(self._rbac.permission_codes_for_role(role_id))

    def replace_role_permissions(self, role_id: int, permission_ids: list[int]) -> None:
        existing = list(
            self._db.scalars(
                select(RolePermission).where(RolePermission.role_id == role_id)
            ).all()
        )
        for row in existing:
            self._db.delete(row)
        self._db.flush()
        for permission_id in permission_ids:
            self._db.add(RolePermission(role_id=role_id, permission_id=permission_id))
        self._db.flush()

    def assignment_counts(self, role_id: int) -> tuple[int, int, int]:
        global_count = self._db.scalar(
            select(func.count()).select_from(Membership).where(
                Membership.role_id == role_id,
                Membership.scope_type == "global",
            )
        ) or 0
        task_count = self._db.scalar(
            select(func.count()).select_from(Membership).where(
                Membership.role_id == role_id,
                Membership.scope_type == "task",
            )
        ) or 0
        token_count = self._db.scalar(
            select(func.count()).select_from(ApiToken).where(
                ApiToken.role_id == role_id,
                ApiToken.revoked_at.is_(None),
            )
        ) or 0
        return int(global_count), int(task_count), int(token_count)

    def delete_role(self, role: Role) -> None:
        self._db.delete(role)

    def list_memberships(self) -> list[Membership]:
        return list(
            self._db.scalars(
                select(Membership).order_by(Membership.id.asc())
            ).all()
        )

    def get_membership(self, membership_id: int) -> Membership | None:
        return self._db.get(Membership, membership_id)

    def global_membership(
        self, user_id: int, role_id: int
    ) -> Membership | None:
        return self._db.scalar(
            select(Membership).where(
                Membership.user_id == user_id,
                Membership.role_id == role_id,
                Membership.scope_type == "global",
                Membership.scope_task_id.is_(None),
            )
        )

    def global_memberships_for_user(self, user_id: int) -> list[Membership]:
        return list(
            self._db.scalars(
                select(Membership).where(
                    Membership.user_id == user_id,
                    Membership.scope_type == "global",
                )
            ).all()
        )

    def add_membership(self, membership: Membership) -> Membership:
        self._db.add(membership)
        self._db.flush()
        return membership

    def delete_membership(self, membership: Membership) -> None:
        self._db.delete(membership)

    def user_ids_with_permission(self, code: str) -> set[int]:
        rows = self._db.scalars(
            select(Membership.user_id)
            .join(Role, Role.id == Membership.role_id)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(Permission.code == code)
        ).all()
        return {int(user_id) for user_id in rows}

    def get_task(self, task_id: int) -> Task | None:
        return self._db.get(Task, task_id)

    def commit(self) -> None:
        self._db.commit()

    def refresh(self, obj: object) -> None:
        self._db.refresh(obj)
