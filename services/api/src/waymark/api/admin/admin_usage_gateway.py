from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from waymark.models import (
    ApiToken,
    ApiTokenRequestLog,
    Artifact,
    McpToolCallLog,
    Membership,
    PushSubscription,
    RegistrationInvite,
    Role,
    Task,
    TaskComment,
    TaskEvent,
    User,
    WebhookSubscription,
)


class AdminUsageGateway:
    """Aggregate-only queries for anonymized instance usage."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def count_users(self) -> int:
        return int(self._db.scalar(select(func.count()).select_from(User)) or 0)

    def count_roles(self, *, custom_only: bool = False) -> int:
        stmt = select(func.count()).select_from(Role)
        if custom_only:
            stmt = stmt.where(Role.is_system.is_(False))
        return int(self._db.scalar(stmt) or 0)

    def membership_counts_by_scope(self) -> tuple[int, int]:
        global_count = self._db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.scope_type == "global")
        ) or 0
        task_count = self._db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.scope_type == "task")
        ) or 0
        return int(global_count), int(task_count)

    def memberships_by_role(self) -> list[tuple[str, int, int]]:
        rows = self._db.execute(
            select(
                Role.name,
                Membership.scope_type,
                func.count(Membership.id),
            )
            .join(Role, Role.id == Membership.role_id)
            .group_by(Role.name, Membership.scope_type)
        ).all()
        by_role: dict[str, list[int]] = {}
        for name, scope, count in rows:
            bucket = by_role.setdefault(str(name), [0, 0])
            if scope == "task":
                bucket[1] = int(count)
            else:
                bucket[0] = int(count)
        return [(name, counts[0], counts[1]) for name, counts in sorted(by_role.items())]

    def token_counts(self) -> tuple[int, int]:
        active = self._db.scalar(
            select(func.count())
            .select_from(ApiToken)
            .where(ApiToken.revoked_at.is_(None))
        ) or 0
        revoked = self._db.scalar(
            select(func.count())
            .select_from(ApiToken)
            .where(ApiToken.revoked_at.is_not(None))
        ) or 0
        return int(active), int(revoked)

    def task_totals(self) -> tuple[int, int]:
        total = self._db.scalar(select(func.count()).select_from(Task)) or 0
        archived = self._db.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.archived_at.is_not(None))
        ) or 0
        return int(total), int(archived)

    def tasks_by_status(self) -> list[tuple[str, int]]:
        rows = self._db.execute(
            select(Task.status, func.count(Task.id)).group_by(Task.status)
        ).all()
        return [(str(status), int(count)) for status, count in rows]

    def completions_in_window(self, since: datetime) -> int:
        return int(
            self._db.scalar(
                select(func.count())
                .select_from(Task)
                .where(Task.completed_at.is_not(None), Task.completed_at >= since)
            )
            or 0
        )

    def completion_times(self, since: datetime) -> list[datetime]:
        rows = self._db.scalars(
            select(Task.completed_at).where(
                Task.completed_at.is_not(None), Task.completed_at >= since
            )
        ).all()
        return [row for row in rows if row is not None]

    def comments_in_window(self, since: datetime) -> int:
        return int(
            self._db.scalar(
                select(func.count())
                .select_from(TaskComment)
                .where(TaskComment.created_at >= since)
            )
            or 0
        )

    def events_in_window(self, since: datetime) -> list[TaskEvent]:
        return list(
            self._db.scalars(
                select(TaskEvent).where(TaskEvent.created_at >= since)
            ).all()
        )

    def claim_expiries(self) -> list[datetime | None]:
        return list(
            self._db.scalars(
                select(Task.claim_expires_at).where(
                    Task.claimed_by_token_id.is_not(None)
                )
            ).all()
        )

    def request_logs_in_window(self, since: datetime) -> list[ApiTokenRequestLog]:
        return list(
            self._db.scalars(
                select(ApiTokenRequestLog).where(ApiTokenRequestLog.created_at >= since)
            ).all()
        )

    def mcp_tool_logs_in_window(self, since: datetime) -> list[McpToolCallLog]:
        return list(
            self._db.scalars(
                select(McpToolCallLog).where(McpToolCallLog.created_at >= since)
            ).all()
        )

    def artifact_totals(self) -> tuple[int, int, list[tuple[str, int]]]:
        count = int(self._db.scalar(select(func.count()).select_from(Artifact)) or 0)
        stored = int(
            self._db.scalar(select(func.coalesce(func.sum(Artifact.byte_size), 0))) or 0
        )
        rows = self._db.execute(
            select(Artifact.kind, func.count(Artifact.id)).group_by(Artifact.kind)
        ).all()
        by_kind = [(str(kind), int(n)) for kind, n in rows]
        return count, stored, by_kind

    def count_push_subscriptions(self) -> int:
        return int(
            self._db.scalar(select(func.count()).select_from(PushSubscription)) or 0
        )

    def count_webhooks(self) -> int:
        return int(
            self._db.scalar(select(func.count()).select_from(WebhookSubscription)) or 0
        )

    def invite_counts(self) -> tuple[int, int]:
        open_count = self._db.scalar(
            select(func.count())
            .select_from(RegistrationInvite)
            .where(RegistrationInvite.consumed_at.is_(None))
        ) or 0
        consumed = self._db.scalar(
            select(func.count())
            .select_from(RegistrationInvite)
            .where(RegistrationInvite.consumed_at.is_not(None))
        ) or 0
        return int(open_count), int(consumed)
