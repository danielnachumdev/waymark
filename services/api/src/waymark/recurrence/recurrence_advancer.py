from datetime import UTC, datetime

from waymark.models import Task
from waymark.recurrence.next_due_calculator import NextDueCalculator
from waymark.recurrence.recurrence_codec import RecurrenceCodec
from waymark.schemas.recurrence import RecurrenceRule


class RecurrenceAdvanceResult:
    def __init__(
        self,
        *,
        advanced: bool,
        previous_due: datetime | None,
        next_due: datetime | None,
        rule: RecurrenceRule | None,
    ) -> None:
        self.advanced = advanced
        self.previous_due = previous_due
        self.next_due = next_due
        self.rule = rule


class RecurrenceAdvancer:
    """Advance a recurring task in place after a completion cycle."""

    def __init__(
        self,
        codec: RecurrenceCodec | None = None,
        calculator: NextDueCalculator | None = None,
    ) -> None:
        self._codec = codec or RecurrenceCodec()
        self._calc = calculator or NextDueCalculator()

    def try_advance(self, task: Task, *, completed_at: datetime | None = None) -> RecurrenceAdvanceResult:
        rule = self._codec.decode_or_none(task.recurrence_json)
        if rule is None:
            return RecurrenceAdvanceResult(
                advanced=False,
                previous_due=task.due_at,
                next_due=None,
                rule=None,
            )
        when = completed_at or datetime.now(UTC)
        previous = task.due_at
        next_due = self._calc.next_due(
            rule, current_due=task.due_at, completed_at=when
        )
        if next_due is None:
            # Series ended: bump done count for COUNT, keep rule for history.
            ended = rule.model_copy(
                update={"occurrences_done": rule.occurrences_done + 1}
            )
            task.recurrence_json = self._codec.encode(ended)
            return RecurrenceAdvanceResult(
                advanced=False,
                previous_due=previous,
                next_due=None,
                rule=ended,
            )
        updated = rule.model_copy(
            update={"occurrences_done": rule.occurrences_done + 1}
        )
        task.recurrence_json = self._codec.encode(updated)
        task.due_at = next_due
        task.due_horizon = "exact"
        task.status = "backlog"
        task.completed_at = None
        task.cancelled_at = None
        task.outcome_json = None
        task.last_error = None
        task.status_reason = None
        task.claimed_by_token_id = None
        task.claimed_by_token = None
        task.claim_expires_at = None
        return RecurrenceAdvanceResult(
            advanced=True,
            previous_due=previous,
            next_due=next_due,
            rule=updated,
        )
