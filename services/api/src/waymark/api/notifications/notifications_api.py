from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from waymark.api.notifications.notification_service import NotificationService
from waymark.auth import Principal, RequirePermission
from waymark.db import DbSession
from waymark.schemas.notifications import NotificationOut, UnreadCountOut

CanRead = Annotated[Principal, Depends(RequirePermission("tasks:read"))]
NotificationSortParam = Literal["newest", "oldest"]
KindFilter = Annotated[list[str] | None, Query()]


class NotificationsApi:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/notifications", tags=["notifications"])
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "",
            self.list_notifications,
            methods=["GET"],
            response_model=list[NotificationOut],
        )
        self.router.add_api_route(
            "/unread-count",
            self.unread_count,
            methods=["GET"],
            response_model=UnreadCountOut,
        )
        self.router.add_api_route(
            "/read-all",
            self.mark_all_read,
            methods=["POST"],
            response_model=UnreadCountOut,
        )
        self.router.add_api_route(
            "/{notification_id}/read",
            self.mark_read,
            methods=["POST"],
            response_model=NotificationOut,
        )

    def list_notifications(
        self,
        db: DbSession,
        principal: CanRead,
        unread_only: Annotated[bool, Query()] = False,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        kind: KindFilter = None,
        sort: Annotated[NotificationSortParam, Query()] = "newest",
    ) -> list[NotificationOut]:
        return NotificationService(db).list_for_user(
            principal,
            unread_only=unread_only,
            limit=limit,
            kinds=kind,
            sort=sort,
        )

    def unread_count(
        self,
        db: DbSession,
        principal: CanRead,
        kind: KindFilter = None,
    ) -> UnreadCountOut:
        return NotificationService(db).unread_count(principal, kinds=kind)

    def mark_read(
        self, notification_id: int, db: DbSession, principal: CanRead
    ) -> NotificationOut:
        return NotificationService(db).mark_read(principal, notification_id)

    def mark_all_read(
        self,
        db: DbSession,
        principal: CanRead,
        kind: KindFilter = None,
    ) -> UnreadCountOut:
        return NotificationService(db).mark_all_read(principal, kinds=kind)


notifications_api = NotificationsApi()
