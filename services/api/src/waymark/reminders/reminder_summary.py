from waymark.schemas.reminders import TaskReminder


class ReminderSummary:
    """Locale-neutral English summaries for API / SPA."""

    def summarize_one(self, reminder: TaskReminder) -> str:
        if reminder.amount == 0:
            return "At due time"
        unit = reminder.unit
        n = reminder.amount
        if unit == "minutes":
            return "At due time" if n == 0 else f"{n} minute{'s' if n != 1 else ''} before"
        if unit == "hours":
            return f"{n} hour{'s' if n != 1 else ''} before"
        if unit == "days":
            return f"{n} day{'s' if n != 1 else ''} before"
        if unit == "weeks":
            return f"{n} week{'s' if n != 1 else ''} before"
        return f"{n} month{'s' if n != 1 else ''} before"

    def summarize(self, items: list[TaskReminder]) -> str | None:
        if not items:
            return None
        return "; ".join(self.summarize_one(item) for item in items)
