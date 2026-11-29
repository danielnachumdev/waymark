from fastapi import APIRouter, status

from waymark.api.calendar_feeds.calendar_feed_service import CalendarFeedService
from waymark.auth import AuthenticatedPrincipal
from waymark.db import DbSession
from waymark.schemas.calendar_feed import (
    CalendarFeedCreate,
    CalendarFeedCreatedOut,
    CalendarFeedOut,
    CalendarFeedUpdate,
)


class MeCalendarFeedApi:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/me/calendar-feeds", tags=["calendar-feed"])
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "",
            self.list_feeds,
            methods=["GET"],
            response_model=list[CalendarFeedOut],
        )
        self.router.add_api_route(
            "",
            self.create,
            methods=["POST"],
            response_model=CalendarFeedCreatedOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/{feed_id}",
            self.update,
            methods=["PATCH"],
            response_model=CalendarFeedOut,
        )
        self.router.add_api_route(
            "/{feed_id}/revoke",
            self.revoke,
            methods=["POST"],
            response_model=CalendarFeedOut,
        )

    def list_feeds(
        self, db: DbSession, principal: AuthenticatedPrincipal
    ) -> list[CalendarFeedOut]:
        return CalendarFeedService(db).list_feeds(principal)

    def create(
        self,
        body: CalendarFeedCreate,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> CalendarFeedCreatedOut:
        return CalendarFeedService(db).create(principal, body)

    def update(
        self,
        feed_id: int,
        body: CalendarFeedUpdate,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> CalendarFeedOut:
        return CalendarFeedService(db).update(principal, feed_id, body)

    def revoke(
        self, feed_id: int, db: DbSession, principal: AuthenticatedPrincipal
    ) -> CalendarFeedOut:
        return CalendarFeedService(db).revoke(principal, feed_id)


me_calendar_feed_api = MeCalendarFeedApi()
