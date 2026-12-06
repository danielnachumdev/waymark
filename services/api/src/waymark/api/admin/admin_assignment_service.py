from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.admin.admin_access_gateway import AdminAccessGateway
from waymark.models import Membership, Role
from waymark.schemas.admin_access import AdminAssignmentCreate, AdminAssignmentOut

_ADMIN_PERMISSION = "users:admin"


class AdminAssignmentService:
    """Global role assignments, plus a read of task-scoped memberships."""

    def __init__(self, db: Session) -> None:
        self._gateway = AdminAccessGateway(db)

    def require_role(self, role_id: int | None) -> Role:
        if role_id is None:
            role = self._gateway.role_by_name("member")
            if role is None:
                raise HTTPException(
                    status.HTTP_500_INTERNAL_SERVER_ERROR, "RBAC not seeded"
                )
            return role
        role = self._gateway.get_role(role_id)
        if role is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown role_id")
        return role

    def list_assignments(self) -> list[AdminAssignmentOut]:
        return [self._out(row) for row in self._gateway.list_memberships()]

    def assign_global(self, body: AdminAssignmentCreate) -> AdminAssignmentOut:
        user = self._gateway.get_user(body.user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        role = self.require_role(body.role_id)
        if self._gateway.global_membership(user.id, role.id) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "User already has this global role"
            )
        membership = self._gateway.add_membership(
            Membership(
                user_id=user.id,
                role_id=role.id,
                scope_type="global",
                scope_task_id=None,
            )
        )
        self._gateway.commit()
        self._gateway.refresh(membership)
        return self._out(membership)

    def revoke(self, membership_id: int) -> None:
        membership = self._gateway.get_membership(membership_id)
        if membership is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")
        if membership.scope_type != "global":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Task shares are managed from the task",
            )
        self._assert_keeps_workspace_role(membership)
        self._assert_keeps_admin(membership)
        self._gateway.delete_membership(membership)
        self._gateway.commit()

    def _assert_keeps_workspace_role(self, membership: Membership) -> None:
        remaining = [
            row
            for row in self._gateway.global_memberships_for_user(membership.user_id)
            if row.id != membership.id
        ]
        if not remaining:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "User must keep at least one global role",
            )

    def _assert_keeps_admin(self, membership: Membership) -> None:
        admin_ids = self._gateway.user_ids_with_permission(_ADMIN_PERMISSION)
        if membership.user_id not in admin_ids:
            return
        role_codes = set(self._gateway.permission_codes_for_role(membership.role_id))
        if _ADMIN_PERMISSION not in role_codes:
            return
        remaining_admin = self._admins_after_revoke(membership, admin_ids)
        if not remaining_admin:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot remove the last user administrator",
            )

    def _admins_after_revoke(
        self, membership: Membership, admin_ids: set[int]
    ) -> set[int]:
        remaining = set(admin_ids)
        leftover = [
            row
            for row in self._gateway.global_memberships_for_user(membership.user_id)
            if row.id != membership.id
        ]
        task_rows = [
            row
            for row in self._gateway.list_memberships()
            if row.user_id == membership.user_id and row.scope_type == "task"
        ]
        still_admin = False
        for row in leftover + task_rows:
            if _ADMIN_PERMISSION in self._gateway.permission_codes_for_role(row.role_id):
                still_admin = True
                break
        if not still_admin:
            remaining.discard(membership.user_id)
        return remaining

    def _out(self, membership: Membership) -> AdminAssignmentOut:
        user = self._gateway.get_user(membership.user_id)
        role = self._gateway.get_role(membership.role_id)
        if user is None or role is None:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR, "Assignment is incomplete"
            )
        task_public_id = None
        task_number = None
        task_title = None
        if membership.scope_task_id is not None:
            task = self._gateway.get_task(membership.scope_task_id)
            if task is not None:
                task_public_id = task.public_id
                task_number = task.owner_task_number
                task_title = task.title
        return AdminAssignmentOut(
            id=membership.id,
            user_id=user.id,
            user_email=user.email,
            user_display_name=user.display_name,
            role_id=role.id,
            role_name=role.name,
            scope_type=membership.scope_type,
            scope_task_id=task_public_id,
            task_number=task_number,
            task_title=task_title,
            created_at=membership.created_at,
        )
