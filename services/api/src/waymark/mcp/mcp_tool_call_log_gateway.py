from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from waymark.models import McpToolCallLog


class McpToolCallLogGateway:
    """Raw mcp_tool_call_logs access."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, row: McpToolCallLog) -> McpToolCallLog:
        self._db.add(row)
        self._db.flush()
        return row

    def delete_older_than(self, cutoff: datetime) -> int:
        result = self._db.execute(
            delete(McpToolCallLog).where(McpToolCallLog.created_at < cutoff)
        )
        return int(result.rowcount or 0)

    def count_for_token(self, token_id: int) -> int:
        return int(
            self._db.scalar(
                select(func.count())
                .select_from(McpToolCallLog)
                .where(McpToolCallLog.token_id == token_id)
            )
            or 0
        )

    def delete_oldest_excess(self, token_id: int, keep: int) -> int:
        if keep < 0:
            return 0
        excess = self.count_for_token(token_id) - keep
        if excess <= 0:
            return 0
        oldest_ids = list(
            self._db.scalars(
                select(McpToolCallLog.id)
                .where(McpToolCallLog.token_id == token_id)
                .order_by(
                    McpToolCallLog.created_at.asc(),
                    McpToolCallLog.id.asc(),
                )
                .limit(excess)
            ).all()
        )
        if not oldest_ids:
            return 0
        result = self._db.execute(
            delete(McpToolCallLog).where(McpToolCallLog.id.in_(oldest_ids))
        )
        return int(result.rowcount or 0)

    def commit(self) -> None:
        self._db.commit()
