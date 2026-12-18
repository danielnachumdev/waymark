import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token

from waymark.config import Settings, get_settings
from waymark.db import database
from waymark.mcp.mcp_tool_call_log_gateway import McpToolCallLogGateway
from waymark.models import McpToolCallLog

_log = logging.getLogger(__name__)

_TOOL_MAX = 64
_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


@dataclass(frozen=True)
class McpToolCallSnapshot:
    token_id: int
    tool_name: str
    status_code: int


class McpToolUsageRecorder:
    """Persist one MCP tool-call row and prune retention caps."""

    def __init__(self, *, settings: Settings | None = None) -> None:
        self._settings = settings

    def record_result(self, tool_name: str, result: Any) -> None:
        cfg = self._settings if self._settings is not None else get_settings()
        if not cfg.token_usage_log_enabled:
            return
        token_id = self._token_id()
        if token_id is None:
            return
        self.record(
            McpToolCallSnapshot(
                token_id=token_id,
                tool_name=self._sanitize_tool(tool_name),
                status_code=self._status_from_result(result),
            )
        )

    def record(self, snapshot: McpToolCallSnapshot) -> None:
        cfg = self._settings if self._settings is not None else get_settings()
        if not cfg.token_usage_log_enabled:
            return
        db = database.SessionLocal()
        try:
            gateway = McpToolCallLogGateway(db)
            gateway.add(
                McpToolCallLog(
                    token_id=snapshot.token_id,
                    tool_name=snapshot.tool_name,
                    status_code=int(snapshot.status_code),
                )
            )
            self._prune(gateway, cfg, snapshot.token_id)
            gateway.commit()
        except Exception:  # noqa: BLE001 — usage logging must never fail the tool
            _log.exception("mcp tool usage log write failed")
            db.rollback()
        finally:
            db.close()

    def _prune(
        self, gateway: McpToolCallLogGateway, cfg: Settings, token_id: int
    ) -> None:
        days = max(1, cfg.token_usage_log_retention_days)
        cutoff = datetime.now(UTC) - timedelta(days=days)
        gateway.delete_older_than(cutoff)
        gateway.delete_oldest_excess(
            token_id, keep=max(0, cfg.token_usage_log_max_rows_per_token)
        )

    @staticmethod
    def _token_id() -> int | None:
        access = get_access_token()
        if access is None:
            return None
        claims = access.claims or {}
        token_id = claims.get("token_id")
        return token_id if isinstance(token_id, int) else None

    @staticmethod
    def _sanitize_tool(name: str) -> str:
        cleaned = (name or "").strip()[:_TOOL_MAX]
        if _TOOL_NAME.match(cleaned):
            return cleaned
        return "unknown"

    @staticmethod
    def _status_from_result(result: Any) -> int:
        if isinstance(result, dict) and result.get("error") is True:
            status = result.get("status")
            if isinstance(status, int):
                return status
            return 500
        return 200
