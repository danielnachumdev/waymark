from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from waymark.db import Base, UTCDateTime

if TYPE_CHECKING:
    from waymark.models.api_token import ApiToken


class McpToolCallLog(Base):
    """Per MCP tool invocation (no args, secrets, or Authorization)."""

    __tablename__ = "mcp_tool_call_logs"
    __table_args__ = (
        Index("ix_mcp_tool_call_logs_token_created", "token_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    token_id: Mapped[int] = mapped_column(
        ForeignKey("api_tokens.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now(), index=True
    )
    tool_name: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)

    token: Mapped["ApiToken"] = relationship()
