"""add optional task duration_minutes for timed calendar events

Revision ID: ac1a2b3c4d5e6
Revises: ab1a2b3c4d5e6
Create Date: 2026-12-26 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ac1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "ab1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(sa.Column("duration_minutes", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_column("duration_minutes")
