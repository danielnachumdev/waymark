"""Map API HTTP errors to tool-facing dicts (models should see status + body)."""

from typing import Any

from waymark_mcp.http_gateway import ApiHttpError


def call_or_error(fn) -> Any:
    try:
        return fn()
    except ApiHttpError as exc:
        return {
            "error": True,
            "status": exc.status,
            "detail": exc.body[:2000],
            "hint": _hint(exc.status),
        }


def _hint(status: int) -> str | None:
    if status == 401:
        return "Check WAYMARK_API_TOKEN"
    if status == 403:
        return "Token role lacks permission"
    if status == 409:
        return "Agent writes need an active claim/lease on the task (claim_task first)"
    return None
