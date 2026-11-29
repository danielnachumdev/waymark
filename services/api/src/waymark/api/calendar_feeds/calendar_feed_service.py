import secrets
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.calendar_feeds.calendar_feed_gateway import CalendarFeedGateway
from waymark.api.calendar_feeds.calendar_ics_builder import CalendarIcsBuilder
from waymark.api.tasks.task_gateway import TaskGateway
from waymark.auth.principal import Principal
from waymark.auth.task_access_service import TaskAccessService
from waymark.models import CalendarFeed
from waymark.schemas.calendar_feed import (
    CalendarFeedCreate,
    CalendarFeedCreatedOut,
    CalendarFeedOut,
    CalendarFeedUpdate,
)
from waymark.security import api_token_hasher

TOKEN_PREFIX = "wcf_"


class CalendarFeedService:
    """Mint, list, rename, revoke, and render user ICS calendar feeds."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._gateway = CalendarFeedGateway(db)
        self._tasks = TaskGateway(db)
        self._access = TaskAccessService(db)
        self._ics = CalendarIcsBuilder()

    def list_feeds(self, principal: Principal) -> list[CalendarFeedOut]:
        return [
            self._out(row)
            for row in self._gateway.list_active_for_user(principal.user_id)
        ]

    def create(
        self, principal: Principal, body: CalendarFeedCreate
    ) -> CalendarFeedCreatedOut:
        raw = self._mint_raw_token()
        row = CalendarFeed(
            user_id=principal.user_id,
            name=body.name.strip(),
            redacted=body.redacted,
            token_hash=api_token_hasher.hash(raw),
            expires_at=body.expires_at,
        )
        self._gateway.add(row)
        self._gateway.commit()
        self._gateway.refresh(row)
        return CalendarFeedCreatedOut(**self._out(row).model_dump(), token=raw)

    def update(
        self, principal: Principal, feed_id: int, body: CalendarFeedUpdate
    ) -> CalendarFeedOut:
        row = self._require_owned_active(principal.user_id, feed_id)
        row.name = body.name.strip()
        self._gateway.commit()
        self._gateway.refresh(row)
        return self._out(row)

    def revoke(self, principal: Principal, feed_id: int) -> CalendarFeedOut:
        row = self._require_owned_active(principal.user_id, feed_id)
        row.revoked_at = datetime.now(UTC)
        self._gateway.commit()
        self._gateway.refresh(row)
        return self._out(row)

    def render_ics(self, raw_token: str, *, app_origin: str) -> bytes:
        row = self._require_active_by_token(raw_token)
        row.last_accessed_at = datetime.now(UTC)
        self._gateway.commit()
        accessible = self._access.accessible_task_ids_select(row.user_id)
        tasks = self._tasks.list_open_dated(accessible)
        mode = "redacted" if row.redacted else "full"
        return self._ics.build(
            tasks,
            feed_owner_user_id=row.user_id,
            app_origin=app_origin,
            mode=mode,
        )

    def _require_owned_active(self, user_id: int, feed_id: int) -> CalendarFeed:
        row = self._gateway.get_for_user(user_id, feed_id)
        if row is None or row.revoked_at is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar feed not found")
        return row

    def _require_active_by_token(self, raw_token: str) -> CalendarFeed:
        row = self._gateway.by_token_hash(api_token_hasher.hash(raw_token))
        if row is None or row.revoked_at is not None or self._is_expired(row):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar feed not found")
        return row

    @staticmethod
    def _mint_raw_token() -> str:
        return f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"

    @staticmethod
    def _is_expired(row: CalendarFeed) -> bool:
        if row.expires_at is None:
            return False
        expires = row.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return expires <= datetime.now(UTC)

    @staticmethod
    def _out(row: CalendarFeed) -> CalendarFeedOut:
        return CalendarFeedOut(
            id=row.id,
            name=row.name,
            redacted=row.redacted,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
            last_accessed_at=row.last_accessed_at,
            created_at=row.created_at,
        )
