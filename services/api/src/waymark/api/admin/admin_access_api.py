from typing import Annotated

from fastapi import APIRouter, Depends, status

from waymark.api.admin.admin_assignment_service import AdminAssignmentService
from waymark.api.admin.admin_role_catalog_service import AdminRoleCatalogService
from waymark.api.admin.admin_user_directory_service import AdminUserDirectoryService
from waymark.api.password_resets import PasswordResetService
from waymark.auth import Principal, RequirePermission
from waymark.db import DbSession
from waymark.schemas.admin_access import (
    AdminAssignmentCreate,
    AdminAssignmentOut,
    AdminPermissionOut,
    AdminRoleCreate,
    AdminRoleOut,
    AdminRoleUpdate,
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
)
from waymark.schemas.password_resets import PasswordResetCreatedOut

CanAdminUsers = Annotated[Principal, Depends(RequirePermission("users:admin"))]


class AdminAccessApi:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/admin", tags=["admin"])
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "/permissions",
            self.list_permissions,
            methods=["GET"],
            response_model=list[AdminPermissionOut],
        )
        self.router.add_api_route(
            "/users",
            self.list_users,
            methods=["GET"],
            response_model=list[AdminUserOut],
        )
        self.router.add_api_route(
            "/users",
            self.create_user,
            methods=["POST"],
            response_model=AdminUserOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/users/{user_id}",
            self.update_user,
            methods=["PATCH"],
            response_model=AdminUserOut,
        )
        self.router.add_api_route(
            "/users/{user_id}/password-reset",
            self.create_password_reset,
            methods=["POST"],
            response_model=PasswordResetCreatedOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/roles",
            self.list_roles,
            methods=["GET"],
            response_model=list[AdminRoleOut],
        )
        self.router.add_api_route(
            "/roles",
            self.create_role,
            methods=["POST"],
            response_model=AdminRoleOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/roles/{role_id}",
            self.update_role,
            methods=["PATCH"],
            response_model=AdminRoleOut,
        )
        self.router.add_api_route(
            "/roles/{role_id}",
            self.delete_role,
            methods=["DELETE"],
            status_code=status.HTTP_204_NO_CONTENT,
        )
        self.router.add_api_route(
            "/assignments",
            self.list_assignments,
            methods=["GET"],
            response_model=list[AdminAssignmentOut],
        )
        self.router.add_api_route(
            "/assignments",
            self.create_assignment,
            methods=["POST"],
            response_model=AdminAssignmentOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/assignments/{membership_id}",
            self.revoke_assignment,
            methods=["DELETE"],
            status_code=status.HTTP_204_NO_CONTENT,
        )

    def list_permissions(
        self, db: DbSession, principal: CanAdminUsers
    ) -> list[AdminPermissionOut]:
        _ = principal
        return AdminRoleCatalogService(db).list_permissions()

    def list_users(self, db: DbSession, principal: CanAdminUsers) -> list[AdminUserOut]:
        _ = principal
        return AdminUserDirectoryService(db).list_users()

    def create_user(
        self, body: AdminUserCreate, db: DbSession, principal: CanAdminUsers
    ) -> AdminUserOut:
        _ = principal
        return AdminUserDirectoryService(db).create(body)

    def update_user(
        self,
        user_id: int,
        body: AdminUserUpdate,
        db: DbSession,
        principal: CanAdminUsers,
    ) -> AdminUserOut:
        _ = principal
        return AdminUserDirectoryService(db).update(user_id, body)

    def create_password_reset(
        self,
        user_id: int,
        db: DbSession,
        principal: CanAdminUsers,
    ) -> PasswordResetCreatedOut:
        return PasswordResetService(db).mint(principal, user_id)

    def list_roles(self, db: DbSession, principal: CanAdminUsers) -> list[AdminRoleOut]:
        _ = principal
        return AdminRoleCatalogService(db).list_roles()

    def create_role(
        self, body: AdminRoleCreate, db: DbSession, principal: CanAdminUsers
    ) -> AdminRoleOut:
        _ = principal
        return AdminRoleCatalogService(db).create(body)

    def update_role(
        self,
        role_id: int,
        body: AdminRoleUpdate,
        db: DbSession,
        principal: CanAdminUsers,
    ) -> AdminRoleOut:
        _ = principal
        return AdminRoleCatalogService(db).update(role_id, body)

    def delete_role(
        self, role_id: int, db: DbSession, principal: CanAdminUsers
    ) -> None:
        _ = principal
        AdminRoleCatalogService(db).delete(role_id)

    def list_assignments(
        self, db: DbSession, principal: CanAdminUsers
    ) -> list[AdminAssignmentOut]:
        _ = principal
        return AdminAssignmentService(db).list_assignments()

    def create_assignment(
        self,
        body: AdminAssignmentCreate,
        db: DbSession,
        principal: CanAdminUsers,
    ) -> AdminAssignmentOut:
        _ = principal
        return AdminAssignmentService(db).assign_global(body)

    def revoke_assignment(
        self, membership_id: int, db: DbSession, principal: CanAdminUsers
    ) -> None:
        _ = principal
        AdminAssignmentService(db).revoke(membership_id)


admin_access_api = AdminAccessApi()
