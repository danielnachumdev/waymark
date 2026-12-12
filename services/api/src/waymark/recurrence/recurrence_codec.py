import json

from fastapi import HTTPException, status

from waymark.schemas.recurrence import RecurrenceIn, RecurrenceRule


class RecurrenceCodec:
    """Encode/decode persisted task.recurrence_json."""

    def decode(self, raw: str | None) -> RecurrenceRule | None:
        if raw is None or not raw.strip():
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Corrupt recurrence_json",
            ) from exc
        try:
            return RecurrenceRule.model_validate(data)
        except Exception as exc:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Invalid recurrence_json",
            ) from exc

    def encode(self, rule: RecurrenceRule) -> str:
        return rule.model_dump_json()

    def encode_in(self, body: RecurrenceIn, *, occurrences_done: int = 0) -> str:
        return self.encode(body.to_rule(occurrences_done=occurrences_done))

    def decode_or_none(self, raw: str | None) -> RecurrenceRule | None:
        """Soft decode for reads — corrupt rows surface as None."""
        if raw is None or not raw.strip():
            return None
        try:
            data = json.loads(raw)
            return RecurrenceRule.model_validate(data)
        except (json.JSONDecodeError, ValueError, TypeError):
            return None
