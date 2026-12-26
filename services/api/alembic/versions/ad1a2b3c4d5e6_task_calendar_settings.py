"""add per-task ICS include and all-day settings

Revision ID: ad1a2b3c4d5e6
Revises: ac1a2b3c4d5e6
Create Date: 2026-12-26 13:10:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ad1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "ac1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DATE_ONLY = (
    "today",
    "tomorrow",
    "week",
    "next_week",
    "month",
    "next_month",
    "quarter",
    "year",
)


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(
            sa.Column(
                "calendar_include",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "calendar_all_day",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
    horizons = ", ".join(f"'{name}'" for name in _DATE_ONLY)
    op.execute(
        sa.text(
            "UPDATE tasks SET calendar_include = 1, "
            f"calendar_all_day = CASE WHEN due_horizon IN ({horizons}) THEN 1 ELSE 0 END"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_column("calendar_all_day")
        batch_op.drop_column("calendar_include")
