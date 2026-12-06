import re

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.admin.admin_access_gateway import AdminAccessGateway
from waymark.models import Permission, Role
from waymark.schemas.admin_access import (
    AdminPermissionOut,
    AdminRoleCreate,
    AdminRoleOut,
    AdminRoleUpdate,
)

_ROLE_NAME = re.compile(r"^[a-z][a-z0-9_]{1,79}$")


class AdminRoleCatalogService:
    """System and custom role catalog with permission sets."""

    def __init__(self, db: Session) -> None:
        self._gateway = AdminAccessGateway(db)

    def list_permissions(self) -> list[AdminPermissionOut]:
        return [
            AdminPermissionOut.model_validate(row)
            for row in self._gateway.list_permissions()
        ]

    def list_roles(self) -> list[AdminRoleOut]:
        return [self._out(role) for role in self._gateway.list_roles()]

    def create(self, body: AdminRoleCreate) -> AdminRoleOut:
        self._assert_role_name(body.name)
        if self._gateway.role_by_name(body.name) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Role name already exists")
        permissions = self._resolve_permissions(body.permission_codes)
        role = self._gateway.add_role(
            Role(name=body.name, description=body.description, is_system=False)
        )
        self._gateway.replace_role_permissions(role.id, [p.id for p in permissions])
        self._gateway.commit()
        self._gateway.refresh(role)
        return self._out(role)

    def update(self, role_id: int, body: AdminRoleUpdate) -> AdminRoleOut:
        role = self._require_custom_role(role_id)
        if body.description is not None:
            role.description = body.description
        if body.permission_codes is not None:
            permissions = self._resolve_permissions(body.permission_codes)
            self._gateway.replace_role_permissions(role.id, [p.id for p in permissions])
        self._gateway.commit()
        self._gateway.refresh(role)
        return self._out(role)

    def delete(self, role_id: int) -> None:
        role = self._require_custom_role(role_id)
        global_count, task_count, token_count = self._gateway.assignment_counts(role.id)
        if global_count or task_count or token_count:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Role is still assigned to users or tokens",
            )
        self._gateway.delete_role(role)
        self._gateway.commit()

    def _require_custom_role(self, role_id: int) -> Role:
        role = self._gateway.get_role(role_id)
        if role is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")
        if role.is_system:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "System roles cannot be changed"
            )
        return role

    def _assert_role_name(self, name: str) -> None:
        if not _ROLE_NAME.match(name):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Role name must be a lowercase slug",
            )

    def _resolve_permissions(self, codes: list[str]) -> list[Permission]:
        unique = []
        seen: set[str] = set()
        for raw in codes:
            code = raw.strip()
            if not code or code in seen:
                continue
            seen.add(code)
            unique.append(code)
        resolved: list[Permission] = []
        for code in unique:
            permission = self._gateway.permission_by_code(code)
            if permission is None:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, f"Unknown permission: {code}"
                )
            resolved.append(permission)
        return resolved

    def _out(self, role: Role) -> AdminRoleOut:
        global_count, task_count, token_count = self._gateway.assignment_counts(role.id)
        return AdminRoleOut(
            id=role.id,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permission_codes=self._gateway.permission_codes_for_role(role.id),
            global_assignment_count=global_count,
            task_assignment_count=task_count,
            token_count=token_count,
        )
