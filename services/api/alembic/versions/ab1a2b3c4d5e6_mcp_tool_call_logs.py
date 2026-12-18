"""mcp tool call usage logs

Revision ID: ab1a2b3c4d5e6
Revises: aa1a2b3c4d5e6
Create Date: 2026-12-18 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ab1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "aa1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mcp_tool_call_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["token_id"], ["api_tokens.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_mcp_tool_call_logs_token_id",
        "mcp_tool_call_logs",
        ["token_id"],
    )
    op.create_index(
        "ix_mcp_tool_call_logs_created_at",
        "mcp_tool_call_logs",
        ["created_at"],
    )
    op.create_index(
        "ix_mcp_tool_call_logs_token_created",
        "mcp_tool_call_logs",
        ["token_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mcp_tool_call_logs_token_created",
        table_name="mcp_tool_call_logs",
    )
    op.drop_index(
        "ix_mcp_tool_call_logs_created_at",
        table_name="mcp_tool_call_logs",
    )
    op.drop_index(
        "ix_mcp_tool_call_logs_token_id",
        table_name="mcp_tool_call_logs",
    )
    op.drop_table("mcp_tool_call_logs")
