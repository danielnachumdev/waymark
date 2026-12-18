import re

_PUBLIC_ID = re.compile(r"^[0-9A-Za-z]{12}$")
_NUMERIC = re.compile(r"^\d+$")
_TOKENISH = re.compile(r"^[A-Za-z0-9_-]{16,}$")
_STATIC = frozenset(
    {
        "api",
        "health",
        "auth",
        "admin",
        "me",
        "tasks",
        "tokens",
        "webhooks",
        "invites",
        "notifications",
        "artifacts",
        "storage",
        "backup",
        "usage",
        "users",
        "roles",
        "assignments",
        "permissions",
        "contacts",
        "collaborators",
        "preferences",
        "push",
        "subscriptions",
        "calendar-feeds",
        "saved-views",
        "shares",
        "comments",
        "activity",
        "watches",
        "links",
        "content",
        "claim",
        "release",
        "heartbeat",
        "reorder",
        "export",
        "import",
        "status",
        "bootstrap",
        "login",
        "register",
        "logout",
        "version",
        "stats",
        "requests",
        "revoke",
        "external",
        "public",
        "mcp",
    }
)


class AdminPathAnonymizer:
    """Strip ids and secrets from request paths before aggregation."""

    def anonymize(self, path: str) -> str:
        cleaned = path.split("?", 1)[0] or "/"
        parts = cleaned.split("/")
        return "/".join(self._segment(part) for part in parts)

    def _segment(self, part: str) -> str:
        if not part or part in _STATIC:
            return part
        if _NUMERIC.match(part) or _PUBLIC_ID.match(part) or _TOKENISH.match(part):
            return ":id"
        return part
