"""Map FastAPI/HTTPException failures to MCP tool dicts."""

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from waymark.mcp.mcp_tool_usage_recorder import McpToolUsageRecorder


def run_tool(name: str, fn: Callable[[], Any]) -> Any:
    """Run a tool, map errors, and record anonymized usage."""
    result = call_or_error(fn)
    McpToolUsageRecorder().record_result(name, result)
    return result


def call_or_error(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except HTTPException as exc:
        return {
            "error": True,
            "status": exc.status_code,
            "detail": _detail_text(exc.detail),
            "hint": _hint(exc.status_code),
        }
    except ValidationError as exc:
        return {
            "error": True,
            "status": 422,
            "detail": exc.errors(),
            "hint": "Check tool arguments against the schema",
        }


def wrap_list(payload: Any, *, key: str = "items") -> Any:
    """MCPServer expands bare lists into multiple TextContent blocks; wrap once."""
    if isinstance(payload, list):
        return {key: [_jsonable(item) for item in payload]}
    return payload


def dump_model(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [dump_model(item) for item in value]
    return value


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return value


def _detail_text(detail: Any) -> str:
    if isinstance(detail, str):
        return detail[:2000]
    return str(detail)[:2000]


def _hint(status: int) -> str | None:
    if status == 401:
        return "Check Authorization Bearer API token"
    if status == 403:
        return "Token role lacks permission"
    if status == 409:
        return "Agent writes need an active claim/lease on the task (claim_task first)"
    return None
