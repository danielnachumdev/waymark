from typing import Annotated

from fastapi import APIRouter, Depends, Query

from waymark.api.admin.admin_usage_service import AdminUsageService
from waymark.auth import Principal, RequirePermission
from waymark.db import DbSession
from waymark.schemas.admin_usage import AdminUsageOut

CanAdminUsers = Annotated[Principal, Depends(RequirePermission("users:admin"))]


class AdminUsageApi:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/admin", tags=["admin"])
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "/usage",
            self.get_usage,
            methods=["GET"],
            response_model=AdminUsageOut,
        )

    def get_usage(
        self,
        db: DbSession,
        principal: CanAdminUsers,
        window_days: Annotated[int, Query(ge=1, le=90)] = 7,
    ) -> AdminUsageOut:
        _ = principal
        return AdminUsageService(db).overview(window_days=window_days)


admin_usage_api = AdminUsageApi()
