from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

RecurrenceFreq = Literal["daily", "weekly", "monthly", "yearly"]
RecurrenceMode = Literal["schedule", "completion"]
Weekday = Literal["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


class RecurrenceEndsNever(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["never"] = "never"


class RecurrenceEndsUntil(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["until"] = "until"
    until: date


class RecurrenceEndsCount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["count"] = "count"
    count: int = Field(ge=1, le=9999)


RecurrenceEnds = Annotated[
    RecurrenceEndsNever | RecurrenceEndsUntil | RecurrenceEndsCount,
    Field(discriminator="type"),
]


class RecurrenceRule(BaseModel):
    """Persisted + API recurrence rule (advance-in-place)."""

    model_config = ConfigDict(extra="forbid")

    freq: RecurrenceFreq
    interval: int = Field(default=1, ge=1, le=365)
    by_weekday: list[Weekday] | None = None
    by_monthday: int | None = Field(default=None, ge=1, le=31)
    mode: RecurrenceMode = "schedule"
    ends: RecurrenceEnds = Field(default_factory=RecurrenceEndsNever)
    occurrences_done: int = Field(default=0, ge=0, le=9999)

    @model_validator(mode="after")
    def normalize_by_fields(self) -> Self:
        if self.freq == "weekly":
            if self.by_weekday is not None and len(self.by_weekday) == 0:
                raise ValueError("by_weekday must be non-empty when set")
            # Dedupe preserve order
            if self.by_weekday is not None:
                seen: set[str] = set()
                ordered: list[Weekday] = []
                for day in self.by_weekday:
                    if day not in seen:
                        seen.add(day)
                        ordered.append(day)
                self.by_weekday = ordered
        else:
            self.by_weekday = None
        if self.freq != "monthly":
            self.by_monthday = None
        return self


class RecurrenceIn(BaseModel):
    """Client write shape; occurrences_done is server-owned and ignored on write."""

    model_config = ConfigDict(extra="forbid")

    freq: RecurrenceFreq
    interval: int = Field(default=1, ge=1, le=365)
    by_weekday: list[Weekday] | None = None
    by_monthday: int | None = Field(default=None, ge=1, le=31)
    mode: RecurrenceMode = "schedule"
    ends: RecurrenceEnds = Field(default_factory=RecurrenceEndsNever)

    @model_validator(mode="after")
    def normalize_by_fields(self) -> Self:
        probe = RecurrenceRule(
            freq=self.freq,
            interval=self.interval,
            by_weekday=self.by_weekday,
            by_monthday=self.by_monthday,
            mode=self.mode,
            ends=self.ends,
        )
        self.by_weekday = probe.by_weekday
        self.by_monthday = probe.by_monthday
        return self

    def to_rule(self, *, occurrences_done: int = 0) -> RecurrenceRule:
        return RecurrenceRule(
            freq=self.freq,
            interval=self.interval,
            by_weekday=self.by_weekday,
            by_monthday=self.by_monthday,
            mode=self.mode,
            ends=self.ends,
            occurrences_done=occurrences_done,
        )
