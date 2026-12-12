from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReminderUnit = Literal["minutes", "hours", "days", "weeks", "months"]

_MAX_REMINDERS = 8


class TaskReminder(BaseModel):
    """Relative reminder before due_at (calendar-style)."""

    model_config = ConfigDict(extra="forbid")

    amount: int = Field(ge=0, le=999)
    unit: ReminderUnit

    @model_validator(mode="after")
    def zero_only_for_at_due(self) -> Self:
        # amount 0 = at due time (any unit collapses to PT0S)
        return self


class TaskReminders(BaseModel):
    """Ordered list of due reminders (deduped)."""

    model_config = ConfigDict(extra="forbid")

    items: list[TaskReminder] = Field(default_factory=list, max_length=_MAX_REMINDERS)

    @field_validator("items", mode="after")
    @classmethod
    def dedupe_and_sort(cls, items: list[TaskReminder]) -> list[TaskReminder]:
        seen: set[tuple[int, str]] = set()
        out: list[TaskReminder] = []
        for item in items:
            key = (item.amount, item.unit) if item.amount else (0, "minutes")
            normalized = (
                TaskReminder(amount=0, unit="minutes")
                if item.amount == 0
                else item
            )
            key = (normalized.amount, normalized.unit)
            if key in seen:
                continue
            seen.add(key)
            out.append(normalized)
        out.sort(key=_sort_key, reverse=True)
        if len(out) > _MAX_REMINDERS:
            raise ValueError(f"At most {_MAX_REMINDERS} reminders")
        return out


def _sort_key(item: TaskReminder) -> tuple[int, int]:
    """Larger lead time first (months → minutes)."""
    unit_rank = {
        "months": 5,
        "weeks": 4,
        "days": 3,
        "hours": 2,
        "minutes": 1,
    }[item.unit]
    return (unit_rank, item.amount)
