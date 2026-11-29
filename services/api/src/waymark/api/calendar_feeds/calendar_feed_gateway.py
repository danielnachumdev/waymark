from sqlalchemy import select
from sqlalchemy.orm import Session

from waymark.models import CalendarFeed


class CalendarFeedGateway:
    """Raw persistence for ICS calendar feed tokens."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, row: CalendarFeed) -> CalendarFeed:
        self._db.add(row)
        self._db.flush()
        return row

    def get(self, feed_id: int) -> CalendarFeed | None:
        return self._db.get(CalendarFeed, feed_id)

    def get_for_user(self, user_id: int, feed_id: int) -> CalendarFeed | None:
        row = self.get(feed_id)
        if row is None or row.user_id != user_id:
            return None
        return row

    def list_active_for_user(self, user_id: int) -> list[CalendarFeed]:
        return list(
            self._db.scalars(
                select(CalendarFeed)
                .where(
                    CalendarFeed.user_id == user_id,
                    CalendarFeed.revoked_at.is_(None),
                )
                .order_by(CalendarFeed.id.desc())
            ).all()
        )

    def by_token_hash(self, token_hash: str) -> CalendarFeed | None:
        return self._db.scalar(
            select(CalendarFeed).where(CalendarFeed.token_hash == token_hash)
        )

    def commit(self) -> None:
        self._db.commit()

    def refresh(self, row: CalendarFeed) -> None:
        self._db.refresh(row)
