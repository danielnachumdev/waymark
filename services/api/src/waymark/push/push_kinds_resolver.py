import json

from waymark.schemas.notifications import (
    ALLOWED_NOTIFICATION_KINDS,
    DEFAULT_NOTIFICATION_KINDS,
)


class PushKindsResolver:
    """Read push channel kinds from users.preferences_json without importing the API package."""

    def kinds_for(self, preferences_json: str | None) -> frozenset[str]:
        defaults = frozenset(DEFAULT_NOTIFICATION_KINDS)
        data = self._parse_object(preferences_json)
        if "push_notification_kinds" not in data:
            return defaults
        raw = data.get("push_notification_kinds")
        if raw is None:
            return defaults
        if not isinstance(raw, list):
            return defaults
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in raw:
            if not isinstance(item, str) or item not in ALLOWED_NOTIFICATION_KINDS:
                continue
            if item in seen:
                continue
            seen.add(item)
            cleaned.append(item)
        return frozenset(cleaned)

    @staticmethod
    def _parse_object(raw: str | None) -> dict[str, object]:
        if raw is None or raw.strip() == "":
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        return data
