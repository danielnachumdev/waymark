from datetime import UTC, datetime, timedelta
from typing import Literal

from icalendar import Alarm, Calendar, Event

from waymark.db import UTCDateTime
from waymark.models import Task
from waymark.reminders import ReminderCodec, ReminderOffset

_SHARED_PREFIX = "[Shared] "
_TIMED_DURATION = timedelta(minutes=30)
_REFRESH_INTERVAL = timedelta(minutes=30)
_REFRESH_TTL = "PT30M"
# Google keeps an imported event until SEQUENCE rises. This floor is after the
# timed-event rollout, so copies already stored as all-day count as older.
_SCHEDULE_REVISION_AT = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
_SEQUENCE_EPOCH = datetime(2020, 1, 1, tzinfo=UTC)
_SCHEDULE_REVISION = 1
_DATE_ONLY_HORIZONS = frozenset(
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
FeedMode = Literal["full", "redacted"]


class CalendarIcsBuilder:
    """Build RFC 5545 calendar bytes from dated open tasks."""

    def __init__(
        self,
        codec: ReminderCodec | None = None,
        offsets: ReminderOffset | None = None,
    ) -> None:
        self._reminders = codec or ReminderCodec()
        self._offsets = offsets or ReminderOffset()

    def build(
        self,
        tasks: list[Task],
        *,
        feed_owner_user_id: int,
        app_origin: str,
        mode: FeedMode = "full",
    ) -> bytes:
        cal = Calendar()
        cal.add("prodid", "-//Waymark//Calendar Feed//EN")
        cal.add("version", "2.0")
        cal.add("calscale", "GREGORIAN")
        cal.add("method", "PUBLISH")
        cal.add(
            "refresh-interval",
            _REFRESH_INTERVAL,
            parameters={"VALUE": "DURATION"},
        )
        cal.add("x-published-ttl", _REFRESH_TTL)
        cal.add(
            "x-wr-calname",
            "Waymark" if mode == "full" else "Waymark (redacted)",
        )
        origin = app_origin.rstrip("/")
        for task in tasks:
            cal.add_component(
                self._event(
                    task,
                    feed_owner_user_id=feed_owner_user_id,
                    origin=origin,
                    mode=mode,
                )
            )
        return cal.to_ical()

    def _event(
        self,
        task: Task,
        *,
        feed_owner_user_id: int,
        origin: str,
        mode: FeedMode,
    ) -> Event:
        event = Event()
        event.add("uid", f"{task.public_id}@waymark")
        event.add("dtstamp", datetime.now(UTC))
        self._stamp_revision(event, task)
        self._schedule(event, task)
        event.add("summary", self._summary(task, feed_owner_user_id, mode))
        event.add("transp", "TRANSPARENT")
        if mode == "full":
            url = f"{origin}/tasks/{task.public_id}"
            event.add("url", url)
            notes = task.description.strip() if task.description else ""
            event.add("description", f"{notes}\n\n{url}".strip() if notes else url)
        self._attach_alarms(event, task)
        return event

    def _stamp_revision(self, event: Event, task: Task) -> None:
        revised = self._revised_at(task)
        event.add("last-modified", revised)
        event.add("sequence", self._sequence(revised))

    def _revised_at(self, task: Task) -> datetime:
        updated = UTCDateTime.normalize(task.updated_at)
        if updated < _SCHEDULE_REVISION_AT:
            return _SCHEDULE_REVISION_AT
        return updated

    @staticmethod
    def _sequence(revised: datetime) -> int:
        elapsed = int((revised - _SEQUENCE_EPOCH).total_seconds())
        return _SCHEDULE_REVISION + elapsed

    def _schedule(self, event: Event, task: Task) -> None:
        due = task.due_at
        assert due is not None
        # Named horizons stay all-day VALUE=DATE even if duration_minutes is stored.
        # Duration applies only to timed events: due_horizon exact, or unset with a due time.
        if task.due_horizon in _DATE_ONLY_HORIZONS:
            event.add("dtstart", due.date())
            return
        start = UTCDateTime.normalize(due)
        event.add("dtstart", start)
        event.add("dtend", start + self._timed_span(task))

    @staticmethod
    def _timed_span(task: Task) -> timedelta:
        minutes = task.duration_minutes
        if minutes is None or minutes < 1:
            return _TIMED_DURATION
        return timedelta(minutes=minutes)

    def _attach_alarms(self, event: Event, task: Task) -> None:
        if task.due_at is None:
            return
        items = self._reminders.decode_or_empty(task.reminders_json)
        if not items:
            return
        description = task.title or "Waymark task"
        for reminder in items:
            alarm = Alarm()
            alarm.add("action", "DISPLAY")
            alarm.add("description", description)
            relative = self._offsets.relative_timedelta(reminder)
            if relative is not None:
                alarm.add("trigger", relative)
            else:
                alarm.add(
                    "trigger",
                    self._offsets.trigger_at(task.due_at, reminder),
                )
            event.add_component(alarm)

    @staticmethod
    def _summary(task: Task, feed_owner_user_id: int, mode: FeedMode) -> str:
        shared = task.owner_user_id != feed_owner_user_id
        if mode == "redacted":
            label = "Waymark task"
            return f"{_SHARED_PREFIX}{label}" if shared else label
        if shared:
            return f"{_SHARED_PREFIX}{task.title}"
        return task.title
