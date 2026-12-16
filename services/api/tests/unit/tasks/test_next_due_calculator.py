from datetime import UTC, date, datetime

from waymark.recurrence import NextDueCalculator
from waymark.schemas.recurrence import (
    RecurrenceEndsCount,
    RecurrenceEndsNever,
    RecurrenceEndsUntil,
    RecurrenceRule,
)


def _dt(y: int, m: int, d: int, h: int = 17, mi: int = 0) -> datetime:
    return datetime(y, m, d, h, mi, tzinfo=UTC)


def test_daily_schedule_advances_by_interval() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(freq="daily", interval=2, mode="schedule")
    nxt = calc.next_due(rule, current_due=_dt(2026, 1, 1), completed_at=_dt(2026, 1, 1))
    assert nxt == _dt(2026, 1, 3)


def test_weekly_by_weekday() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(
        freq="weekly",
        interval=1,
        by_weekday=["MO", "WE"],
        mode="schedule",
    )
    # Tuesday → next Wed
    nxt = calc.next_due(
        rule, current_due=_dt(2026, 1, 6), completed_at=_dt(2026, 1, 6)
    )  # Tue
    assert nxt is not None
    assert nxt.date() == date(2026, 1, 7)
    assert nxt.weekday() == 2


def test_monthly_clamps_short_month() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(
        freq="monthly", interval=1, by_monthday=31, mode="schedule"
    )
    nxt = calc.next_due(
        rule, current_due=_dt(2026, 1, 31), completed_at=_dt(2026, 1, 31)
    )
    assert nxt is not None
    assert nxt.date() == date(2026, 2, 28)


def test_completion_mode_uses_completion_time() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(freq="daily", interval=3, mode="completion")
    nxt = calc.next_due(
        rule,
        current_due=_dt(2026, 1, 1, 9),
        completed_at=_dt(2026, 1, 5, 15, 30),
    )
    # Preserves due time-of-day (09:00) on completion day + 3
    assert nxt == _dt(2026, 1, 8, 9)


def test_count_ends_series() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(
        freq="daily",
        interval=1,
        mode="schedule",
        ends=RecurrenceEndsCount(count=2),
        occurrences_done=1,
    )
    nxt = calc.next_due(
        rule, current_due=_dt(2026, 1, 1), completed_at=_dt(2026, 1, 1)
    )
    assert nxt is None


def test_until_ends_series() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(
        freq="daily",
        interval=1,
        mode="schedule",
        ends=RecurrenceEndsUntil(until=date(2026, 1, 2)),
    )
    nxt = calc.next_due(
        rule, current_due=_dt(2026, 1, 2), completed_at=_dt(2026, 1, 2)
    )
    assert nxt is None


def test_preview_weekly() -> None:
    calc = NextDueCalculator()
    rule = RecurrenceRule(
        freq="weekly",
        by_weekday=["MO"],
        ends=RecurrenceEndsNever(),
    )
    start = _dt(2026, 1, 5)  # Monday
    dates = [d.date() for d in calc.preview(rule, start=start, limit=3)]
    assert dates == [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19)]
