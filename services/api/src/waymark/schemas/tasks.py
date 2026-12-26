from datetime import datetime
from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from waymark.schemas.recurrence import RecurrenceIn, RecurrenceRule
from waymark.schemas.reminders import TaskReminder

_STATUS_PATTERN = "^(backlog|in_progress|blocked|on_hold|failed|done|cancelled)$"
PAUSE_STATUSES = frozenset({"blocked", "on_hold"})

DueHorizon = Literal[
    "today",
    "tomorrow",
    "week",
    "next_week",
    "month",
    "next_month",
    "quarter",
    "year",
    "exact",
]
DATE_ONLY_DUE_HORIZONS = frozenset(
    {
        "today",
        "tomorrow",
        "week",
        "next_week",
        "month",
        "next_month",
        "quarter",
        "year",
    }
)


def default_calendar_all_day(due_horizon: str | None) -> bool:
    """Named horizon dues default to an all-day calendar event."""
    return due_horizon in DATE_ONLY_DUE_HORIZONS

# Inclusive bounds for optional calendar event length (minutes).
MIN_DURATION_MINUTES = 1
MAX_DURATION_MINUTES = 10_080  # 7 days


def _require_duration_minutes_int(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        # Pydantic turns ValueError into a 422; TypeError escapes as a 500.
        raise ValueError("duration_minutes must be an integer number of minutes")  # noqa: TRY004
    return value


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    priority: int = Field(default=3, ge=1, le=4)
    parent_task_id: str | None = None
    due_at: datetime | None = None
    due_horizon: DueHorizon | None = None
    duration_minutes: int | None = Field(
        default=None, ge=MIN_DURATION_MINUTES, le=MAX_DURATION_MINUTES
    )
    calendar_include: bool = True
    calendar_all_day: bool | None = None
    recurrence: RecurrenceIn | None = None
    reminders: list[TaskReminder] | None = None
    external_id: str | None = Field(default=None, min_length=1, max_length=255)
    require_artifact_on_done: bool = False
    outcome_schema: dict[str, Any] | None = None

    @model_validator(mode="after")
    def recurrence_and_reminders_require_due(self) -> Self:
        if self.recurrence is not None and self.due_at is None:
            raise ValueError("recurrence requires due_at")
        if self.reminders is not None and self.due_at is None:
            raise ValueError("reminders require due_at")
        if self.duration_minutes is not None and self.due_at is None:
            raise ValueError("duration_minutes requires due_at")
        return self

    @field_validator("duration_minutes", mode="before")
    @classmethod
    def duration_minutes_must_be_int(cls, value: object) -> object:
        return _require_duration_minutes_int(value)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    priority: int | None = Field(default=None, ge=1, le=4)
    rank: float | None = None
    parent_task_id: str | None = None
    due_at: datetime | None = None
    due_horizon: DueHorizon | None = None
    clear_due_at: bool = False
    duration_minutes: int | None = Field(
        default=None, ge=MIN_DURATION_MINUTES, le=MAX_DURATION_MINUTES
    )
    clear_duration_minutes: bool = False
    calendar_include: bool | None = None
    calendar_all_day: bool | None = None
    recurrence: RecurrenceIn | None = None
    clear_recurrence: bool = False
    reminders: list[TaskReminder] | None = None
    clear_reminders: bool = False
    clear_parent: bool = False
    external_id: str | None = Field(default=None, min_length=1, max_length=255)
    clear_external_id: bool = False
    require_artifact_on_done: bool | None = None
    outcome_schema: dict[str, Any] | None = None
    clear_outcome_schema: bool = False

    @model_validator(mode="after")
    def recurrence_clear_exclusive(self) -> Self:
        if self.clear_recurrence and self.recurrence is not None:
            raise ValueError("Provide recurrence or clear_recurrence, not both")
        if self.clear_reminders and self.reminders is not None:
            raise ValueError("Provide reminders or clear_reminders, not both")
        if self.clear_due_at and self.recurrence is not None:
            raise ValueError("Cannot set recurrence while clearing due_at")
        if self.clear_due_at and self.reminders is not None:
            raise ValueError("Cannot set reminders while clearing due_at")
        if self.clear_duration_minutes and self.duration_minutes is not None:
            raise ValueError(
                "Provide duration_minutes or clear_duration_minutes, not both"
            )
        if self.clear_due_at and self.duration_minutes is not None:
            raise ValueError("Cannot set duration_minutes while clearing due_at")
        return self

    @field_validator("duration_minutes", mode="before")
    @classmethod
    def duration_minutes_must_be_int(cls, value: object) -> object:
        return _require_duration_minutes_int(value)


class TaskStatusIn(BaseModel):
    status: str = Field(pattern=_STATUS_PATTERN)
    last_error: str | None = Field(default=None, max_length=4000)
    # Optional note when moving to blocked / on_hold (ignored for other statuses).
    reason: str | None = Field(default=None, max_length=4000)
    outcome: dict[str, Any] | None = None


class TaskBulkUpdate(BaseModel):
    task_ids: list[str] = Field(min_length=1, max_length=200)
    status: str | None = Field(default=None, pattern=_STATUS_PATTERN)
    priority: int | None = Field(default=None, ge=1, le=4)
    unread: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> Self:
        if self.status is None and self.priority is None and self.unread is None:
            raise ValueError("Provide status, priority, and/or unread")
        return self


class TaskReorder(BaseModel):
    """Place a task in the owner's global work queue. At most one of before/after; neither = end."""

    before_task_id: str | None = None
    after_task_id: str | None = None

    @model_validator(mode="after")
    def at_most_one_anchor(self) -> Self:
        if self.before_task_id is not None and self.after_task_id is not None:
            raise ValueError("Provide at most one of before_task_id or after_task_id")
        return self


class TaskClaimIn(BaseModel):
    lease_seconds: int = Field(default=900, ge=1, le=86_400)


class TaskOut(BaseModel):
    """API task identity: `id` is short public_id (SOT); `number` is per-viewer #."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    number: int
    owner_user_id: int
    parent_task_id: str | None
    external_id: str | None
    title: str
    description: str | None
    description_refs: list[dict[str, Any]] = []
    status: str
    priority: int
    rank: float
    source: str
    due_at: datetime | None
    due_horizon: DueHorizon | None = None
    duration_minutes: int | None = None
    calendar_include: bool = True
    calendar_all_day: bool = False
    recurrence: RecurrenceRule | None = None
    recurrence_summary: str | None = None
    reminders: list[TaskReminder] = Field(default_factory=list)
    reminders_summary: str | None = None
    claimed_by_token_id: int | None
    claimed_by_token_name: str | None = None
    claim_expires_at: datetime | None
    last_error: str | None
    status_reason: str | None = None
    require_artifact_on_done: bool = False
    outcome_schema_json: str | None = None
    outcome_json: str | None = None
    completed_at: datetime | None
    cancelled_at: datetime | None
    archived_at: datetime | None
    unread: bool = False
    shared: bool = False
    created_at: datetime
    updated_at: datetime

    @field_validator("require_artifact_on_done", mode="before")
    @classmethod
    def _default_require_artifact(cls, value: object) -> object:
        return False if value is None else value

    @field_validator("unread", mode="before")
    @classmethod
    def _default_unread(cls, value: object) -> object:
        return False if value is None else value

    @field_validator("shared", mode="before")
    @classmethod
    def _default_shared(cls, value: object) -> object:
        return False if value is None else value


class TaskEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    type: str
    actor_user_id: int
    actor_token_id: int | None
    actor_token_name: str | None = None
    actor_role_name: str | None = None
    payload_json: str | None
    created_at: datetime


class ArtifactCreate(BaseModel):
    kind: str = Field(pattern="^(link|text|file|json|location)$")
    title: str = Field(min_length=1, max_length=300)
    content_text: str | None = None
    # Base64-encoded bytes for kind=file, optional screenshot on kind=link,
    # and blob replace on update.
    content_base64: str | None = None
    content_type: str | None = Field(default=None, max_length=120)


class ArtifactUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content_text: str | None = None
    content_base64: str | None = None
    content_type: str | None = Field(default=None, max_length=120)
    # Drop stored blob (link screenshot). Mutually exclusive with content_base64.
    clear_blob: bool = False


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    kind: str
    title: str
    content_text: str | None
    storage_key: str | None
    content_type: str | None
    byte_size: int = 0
    created_by_user_id: int
    created_at: datetime
    can_modify: bool = False
    task_title: str | None = None
    task_number: int | None = None


class ArtifactListOut(BaseModel):
    items: list[ArtifactOut]
    total: int
    offset: int
    limit: int
    has_more: bool
    kind_counts: dict[str, int] = Field(default_factory=dict)


class TaskLinkCreate(BaseModel):
    to_task_id: str
    kind: str = Field(
        min_length=1,
        max_length=32,
        pattern=r"^[a-z][a-z0-9_]*$",
        description="Extensible link kind, e.g. blocks, related, duplicate_of",
    )


class TaskLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_task_id: str
    to_task_id: str
    kind: str
    created_by_user_id: int
    created_by_token_id: int | None
    created_at: datetime


class TaskDetailOut(BaseModel):
    task: TaskOut
    events: list[TaskEventOut]
    artifacts: list[ArtifactOut]
    children: list[TaskOut]
    links: list[TaskLinkOut] = []
    watching: bool = False


class TaskShareCreate(BaseModel):
    user_id: int | None = None
    email: str | None = Field(default=None, max_length=320)
    role: str = Field(pattern="^(viewer|commentor|editor)$")

    def resolved_email(self) -> str | None:
        if self.email is None:
            return None
        cleaned = self.email.strip().lower()
        return cleaned or None


class TaskShareOut(BaseModel):
    id: int
    user_id: int
    email: str | None
    display_name: str
    role: str
    created_at: datetime
