from calendar import monthrange
from datetime import UTC, datetime, timedelta

from waymark.schemas.recurrence import RecurrenceRule, Weekday

_WEEKDAY_TO_INDEX: dict[str, int] = {
    "MO": 0,
    "TU": 1,
    "WE": 2,
    "TH": 3,
    "FR": 4,
    "SA": 5,
    "SU": 6,
}
_INDEX_TO_WEEKDAY: dict[int, Weekday] = {
    0: "MO",
    1: "TU",
    2: "WE",
    3: "TH",
    4: "FR",
    5: "SA",
    6: "SU",
}


class NextDueCalculator:
    """Compute the next due_at for a recurrence rule."""

    def next_due(
        self,
        rule: RecurrenceRule,
        *,
        current_due: datetime | None,
        completed_at: datetime,
    ) -> datetime | None:
        """Return next due, or None when the series has ended."""
        done = rule.occurrences_done + 1
        if rule.ends.type == "count" and done >= rule.ends.count:
            return None
        if rule.mode == "completion":
            candidate = self._from_completion(rule, current_due, completed_at)
        else:
            anchor = current_due or completed_at
            candidate = self._from_schedule(rule, after=anchor)
        if rule.ends.type == "until" and candidate.date() > rule.ends.until:
            return None
        return candidate

    def preview(
        self,
        rule: RecurrenceRule,
        *,
        start: datetime,
        limit: int = 5,
    ) -> list[datetime]:
        """First `limit` occurrences at/after start (schedule) or stepping from start."""
        out: list[datetime] = []
        cursor = self._normalize(start)
        remaining = rule.ends.count if rule.ends.type == "count" else limit
        if rule.mode == "schedule":
            # Treat start as first occurrence when previewing a new rule.
            out.append(cursor)
            remaining -= 1
        while len(out) < limit and remaining > 0:
            if rule.mode == "completion":
                nxt = self._add_interval(rule, cursor)
            else:
                nxt = self._from_schedule(rule, after=cursor)
            if rule.ends.type == "until" and nxt.date() > rule.ends.until:
                break
            out.append(nxt)
            cursor = nxt
            remaining -= 1
        return out[:limit]

    def _from_completion(
        self,
        rule: RecurrenceRule,
        current_due: datetime | None,
        completed_at: datetime,
    ) -> datetime:
        base = self._normalize(completed_at)
        if current_due is not None:
            due = self._normalize(current_due)
            base = base.replace(
                hour=due.hour,
                minute=due.minute,
                second=due.second,
                microsecond=due.microsecond,
            )
        return self._add_interval(rule, base)

    def _from_schedule(self, rule: RecurrenceRule, *, after: datetime) -> datetime:
        after_n = self._normalize(after)
        if rule.freq == "daily":
            return after_n + timedelta(days=rule.interval)
        if rule.freq == "weekly":
            return self._next_weekly(rule, after_n)
        if rule.freq == "monthly":
            return self._next_monthly(rule, after_n)
        return self._add_years(after_n, rule.interval)

    def _add_interval(self, rule: RecurrenceRule, when: datetime) -> datetime:
        if rule.freq == "daily":
            return when + timedelta(days=rule.interval)
        if rule.freq == "weekly":
            return when + timedelta(weeks=rule.interval)
        if rule.freq == "monthly":
            return self._add_months(when, rule.interval, day=when.day)
        return self._add_years(when, rule.interval)

    def _next_weekly(self, rule: RecurrenceRule, after: datetime) -> datetime:
        days = rule.by_weekday or [_INDEX_TO_WEEKDAY[after.weekday()]]
        targets = {_WEEKDAY_TO_INDEX[d] for d in days}
        after_monday = after.date() - timedelta(days=after.weekday())
        for offset in range(1, 7 * rule.interval + 8):
            candidate = after + timedelta(days=offset)
            if candidate.weekday() not in targets:
                continue
            cand_monday = candidate.date() - timedelta(days=candidate.weekday())
            weeks = (cand_monday - after_monday).days // 7
            if weeks % rule.interval != 0:
                continue
            return candidate.replace(
                hour=after.hour,
                minute=after.minute,
                second=after.second,
                microsecond=after.microsecond,
            )
        return after + timedelta(weeks=rule.interval)

    def _next_monthly(self, rule: RecurrenceRule, after: datetime) -> datetime:
        day = rule.by_monthday or after.day
        return self._add_months(after, rule.interval, day=day)

    def _add_months(self, when: datetime, months: int, *, day: int) -> datetime:
        month_index = when.month - 1 + months
        year = when.year + month_index // 12
        month = month_index % 12 + 1
        last = monthrange(year, month)[1]
        return when.replace(year=year, month=month, day=min(day, last))

    def _add_years(self, when: datetime, years: int) -> datetime:
        year = when.year + years
        last = monthrange(year, when.month)[1]
        return when.replace(year=year, day=min(when.day, last))

    @staticmethod
    def _normalize(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
