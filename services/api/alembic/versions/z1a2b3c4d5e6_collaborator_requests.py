"""collaborator requests + invite flag; backfill from task shares

Revision ID: z1a2b3c4d5e6
Revises: y1a2b3c4d5e6
Create Date: 2026-12-16 19:50:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "z1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "y1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "collaborator_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("requester_user_id", sa.Integer(), nullable=False),
        sa.Column("addressee_user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["requester_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["addressee_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "requester_user_id",
            "addressee_user_id",
            name="uq_collaborator_request_pair",
        ),
    )
    with op.batch_alter_table("registration_invites") as batch_op:
        batch_op.add_column(
            sa.Column(
                "with_collaborator_request",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
    _backfill_accepted_from_task_shares()


def _backfill_accepted_from_task_shares() -> None:
    """Accepted edges for every pair among owner + sharees on each task."""
    conn = op.get_bind()
    tasks = conn.execute(
        sa.text("SELECT id, owner_user_id FROM tasks")
    ).fetchall()
    pairs: set[tuple[int, int]] = set()
    for task_id, owner_user_id in tasks:
        member_ids = {
            row[0]
            for row in conn.execute(
                sa.text(
                    "SELECT user_id FROM memberships "
                    "WHERE scope_type = 'task' AND scope_task_id = :tid"
                ),
                {"tid": task_id},
            ).fetchall()
        }
        member_ids.add(owner_user_id)
        ordered = sorted(member_ids)
        for i, left in enumerate(ordered):
            for right in ordered[i + 1 :]:
                pairs.add((left, right))
    for requester, addressee in sorted(pairs):
        conn.execute(
            sa.text(
                "INSERT INTO collaborator_requests "
                "(requester_user_id, addressee_user_id, status, created_at, responded_at) "
                "VALUES (:req, :addr, 'accepted', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"req": requester, "addr": addressee},
        )


def downgrade() -> None:
    with op.batch_alter_table("registration_invites") as batch_op:
        batch_op.drop_column("with_collaborator_request")
    op.drop_table("collaborator_requests")
