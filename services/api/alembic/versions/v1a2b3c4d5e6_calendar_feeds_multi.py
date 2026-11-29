"""calendar feeds multi-link

Revision ID: v1a2b3c4d5e6
Revises: u1a2b3c4d5e6
Create Date: 2026-11-29 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "v1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "u1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("calendar_feeds") as batch:
        batch.add_column(sa.Column("name", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("redacted", sa.Boolean(), nullable=True))
        batch.add_column(
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.execute(
        sa.text(
            "UPDATE calendar_feeds SET name = 'calendar', redacted = 0 "
            "WHERE name IS NULL"
        )
    )

    with op.batch_alter_table("calendar_feeds") as batch:
        batch.alter_column("name", existing_type=sa.String(length=120), nullable=False)
        batch.alter_column(
            "redacted",
            existing_type=sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        )
        batch.drop_constraint("uq_calendar_feeds_user_id", type_="unique")


def downgrade() -> None:
    with op.batch_alter_table("calendar_feeds") as batch:
        batch.create_unique_constraint("uq_calendar_feeds_user_id", ["user_id"])
        batch.drop_column("expires_at")
        batch.drop_column("redacted")
        batch.drop_column("name")
