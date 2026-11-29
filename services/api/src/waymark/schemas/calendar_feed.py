from datetime import datetime

from pydantic import BaseModel, Field


class CalendarFeedCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    redacted: bool = False
    expires_at: datetime | None = None


class CalendarFeedUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class CalendarFeedOut(BaseModel):
    id: int
    name: str
    redacted: bool
    expires_at: datetime | None
    revoked_at: datetime | None
    last_accessed_at: datetime | None
    created_at: datetime


class CalendarFeedCreatedOut(CalendarFeedOut):
    token: str
