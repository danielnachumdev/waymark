from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Timestamp column that always round-trips as timezone-aware UTC.

    SQLite has no timezone storage: ``DateTime(timezone=True)`` drops the offset on
    write and returns naive values on read. Binding converts to UTC first so offsets
    are not silently discarded; reading re-attaches UTC.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else self.normalize(value)

    def process_result_value(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        return None if value is None else self.normalize(value)

    @staticmethod
    def normalize(value: datetime) -> datetime:
        """Treat naive values as UTC; convert aware values to UTC."""
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
