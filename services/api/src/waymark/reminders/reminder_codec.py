import json

from fastapi import HTTPException, status

from waymark.schemas.reminders import TaskReminder, TaskReminders


class ReminderCodec:
    """Encode/decode persisted task.reminders_json."""

    def decode(self, raw: str | None) -> list[TaskReminder]:
        if raw is None or not raw.strip():
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Corrupt reminders_json",
            ) from exc
        try:
            if isinstance(data, list):
                return TaskReminders(items=data).items
            return TaskReminders.model_validate(data).items
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Invalid reminders_json",
            ) from exc

    def decode_or_empty(self, raw: str | None) -> list[TaskReminder]:
        if raw is None or not raw.strip():
            return []
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return TaskReminders(items=data).items
            return TaskReminders.model_validate(data).items
        except (json.JSONDecodeError, ValueError, TypeError):
            return []

    def encode(self, items: list[TaskReminder]) -> str | None:
        if not items:
            return None
        return TaskReminders(items=items).model_dump_json()
