from calendar import monthrange
from datetime import UTC, datetime, timedelta

from waymark.schemas.reminders import TaskReminder


class ReminderOffset:
    """Convert reminder offsets relative to a due datetime."""

    def trigger_at(self, due_at: datetime, reminder: TaskReminder) -> datetime:
        due = self._normalize(due_at)
        if reminder.amount == 0:
            return due
        if reminder.unit == "minutes":
            return due - timedelta(minutes=reminder.amount)
        if reminder.unit == "hours":
            return due - timedelta(hours=reminder.amount)
        if reminder.unit == "days":
            return due - timedelta(days=reminder.amount)
        if reminder.unit == "weeks":
            return due - timedelta(weeks=reminder.amount)
        return self._subtract_months(due, reminder.amount)

    def relative_timedelta(self, reminder: TaskReminder) -> timedelta | None:
        """ICS-friendly relative trigger when unit has no month component."""
        if reminder.amount == 0:
            return timedelta(0)
        if reminder.unit == "minutes":
            return timedelta(minutes=-reminder.amount)
        if reminder.unit == "hours":
            return timedelta(hours=-reminder.amount)
        if reminder.unit == "days":
            return timedelta(days=-reminder.amount)
        if reminder.unit == "weeks":
            return timedelta(weeks=-reminder.amount)
        return None

    def _subtract_months(self, when: datetime, months: int) -> datetime:
        month_index = when.month - 1 - months
        year = when.year + month_index // 12
        month = month_index % 12 + 1
        last = monthrange(year, month)[1]
        return when.replace(year=year, month=month, day=min(when.day, last))

    @staticmethod
    def _normalize(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
