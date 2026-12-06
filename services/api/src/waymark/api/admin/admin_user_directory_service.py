from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.admin.admin_access_gateway import AdminAccessGateway
from waymark.api.admin.admin_assignment_service import AdminAssignmentService
from waymark.models import Membership, User
from waymark.schemas.admin_access import (
    AdminUserCreate,
    AdminUserOut,
    AdminUserRoleOut,
    AdminUserUpdate,
)
from waymark.security import password_hasher, password_policy


class AdminUserDirectoryService:
    """List, create, and update workspace users."""

    def __init__(self, db: Session) -> None:
        self._gateway = AdminAccessGateway(db)
        self._assignments = AdminAssignmentService(db)

    def list_users(self) -> list[AdminUserOut]:
        return [self._out(user) for user in self._gateway.list_users()]

    def create(self, body: AdminUserCreate) -> AdminUserOut:
        email = body.email
        if "@" not in email:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid email")
        if self._gateway.user_by_email(email) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        password_policy.validate(body.password, email=email)
        role = self._assignments.require_role(body.role_id)
        user = self._gateway.add_user(
            User(
                email=email,
                display_name=body.display_name,
                password_hash=password_hasher.hash(body.password),
            )
        )
        self._gateway.add_membership(
            Membership(
                user_id=user.id,
                role_id=role.id,
                scope_type="global",
                scope_task_id=None,
            )
        )
        self._gateway.commit()
        self._gateway.refresh(user)
        return self._out(user)

    def update(self, user_id: int, body: AdminUserUpdate) -> AdminUserOut:
        user = self._require_user(user_id)
        if body.email is not None and body.email != (user.email or ""):
            self._assert_email_free(body.email, user.id)
            user.email = body.email
        if body.display_name is not None:
            user.display_name = body.display_name
        self._gateway.commit()
        self._gateway.refresh(user)
        return self._out(user)

    def _require_user(self, user_id: int) -> User:
        user = self._gateway.get_user(user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        return user

    def _assert_email_free(self, email: str, user_id: int) -> None:
        if "@" not in email:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid email")
        existing = self._gateway.user_by_email(email)
        if existing is not None and existing.id != user_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    def _out(self, user: User) -> AdminUserOut:
        roles: list[AdminUserRoleOut] = []
        for membership in self._gateway.global_memberships_for_user(user.id):
            role = self._gateway.get_role(membership.role_id)
            if role is None:
                continue
            roles.append(
                AdminUserRoleOut(
                    membership_id=membership.id,
                    role_id=role.id,
                    role_name=role.name,
                )
            )
        roles.sort(key=lambda row: row.role_name)
        return AdminUserOut(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            created_at=user.created_at,
            global_roles=roles,
        )
