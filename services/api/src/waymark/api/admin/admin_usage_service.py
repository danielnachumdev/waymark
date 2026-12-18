from collections import Counter
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from waymark.api.admin.admin_path_anonymizer import AdminPathAnonymizer
from waymark.api.admin.admin_usage_gateway import AdminUsageGateway
from waymark.models import ApiTokenRequestLog, McpToolCallLog, TaskEvent
from waymark.schemas.admin_usage import (
    AdminUsageOut,
    UsageCountOut,
    UsageDayCountOut,
    UsagePathCountOut,
    UsageRoleAssignmentOut,
)

_TOP_PATHS = 8
_TOP_EVENTS = 12
_TOP_TOOLS = 8


class AdminUsageService:
    """Build instance-wide usage without attaching identity."""

    def __init__(self, db: Session) -> None:
        self._gateway = AdminUsageGateway(db)
        self._paths = AdminPathAnonymizer()

    def overview(self, *, window_days: int) -> AdminUsageOut:
        days = max(1, min(window_days, 90))
        now = datetime.now(UTC)
        since = now - timedelta(days=days)
        events = self._gateway.events_in_window(since)
        logs = self._api_request_logs(self._gateway.request_logs_in_window(since))
        mcp_logs = self._gateway.mcp_tool_logs_in_window(since)
        global_m, task_m = self._gateway.membership_counts_by_scope()
        active_tokens, revoked_tokens = self._gateway.token_counts()
        tasks_total, tasks_archived = self._gateway.task_totals()
        claims_active, claims_expired = self._claim_mix(now)
        artifacts_count, artifact_bytes, by_kind = self._gateway.artifact_totals()
        invites_open, invites_consumed = self._gateway.invite_counts()
        human_events, agent_events = self._actor_mix(events)
        return AdminUsageOut(
            window_days=days,
            generated_at=now,
            users_count=self._gateway.count_users(),
            roles_count=self._gateway.count_roles(),
            custom_roles_count=self._gateway.count_roles(custom_only=True),
            global_memberships_count=global_m,
            task_memberships_count=task_m,
            memberships_by_role=[
                UsageRoleAssignmentOut(
                    role_name=name, global_count=g, task_count=t
                )
                for name, g, t in self._gateway.memberships_by_role()
            ],
            tokens_active=active_tokens,
            tokens_revoked=revoked_tokens,
            tasks_total=tasks_total,
            tasks_archived=tasks_archived,
            tasks_by_status=self._sorted_counts(self._gateway.tasks_by_status()),
            completions_in_window=self._gateway.completions_in_window(since),
            comments_in_window=self._gateway.comments_in_window(since),
            events_in_window=len(events),
            events_by_type=self._event_counts(events),
            human_events_in_window=human_events,
            agent_events_in_window=agent_events,
            claims_active=claims_active,
            claims_expired=claims_expired,
            api_requests_in_window=len(logs),
            api_status_mix=self._status_mix(logs),
            api_top_paths=self._top_paths(logs),
            requests_by_day=self._day_series(
                [row.created_at for row in logs], days=days, now=now
            ),
            mcp_calls_in_window=len(mcp_logs),
            mcp_status_mix=self._mcp_status_mix(mcp_logs),
            mcp_top_tools=self._top_tools(mcp_logs),
            mcp_calls_by_day=self._day_series(
                [row.created_at for row in mcp_logs], days=days, now=now
            ),
            completions_by_day=self._day_series(
                [ts for ts in self._gateway.completion_times(since)],
                days=days,
                now=now,
            ),
            artifacts_count=artifacts_count,
            artifact_bytes=artifact_bytes,
            artifacts_by_kind=self._sorted_counts(by_kind),
            push_subscriptions_count=self._gateway.count_push_subscriptions(),
            webhooks_count=self._gateway.count_webhooks(),
            invites_open=invites_open,
            invites_consumed=invites_consumed,
        )

    def _actor_mix(self, events: list[TaskEvent]) -> tuple[int, int]:
        agent = sum(1 for event in events if event.actor_token_id is not None)
        return len(events) - agent, agent

    def _claim_mix(self, now: datetime) -> tuple[int, int]:
        expiries = self._gateway.claim_expiries()
        active = sum(
            1 for expires in expiries if expires is not None and expires >= now
        )
        return active, len(expiries) - active

    def _event_counts(self, events: list[TaskEvent]) -> list[UsageCountOut]:
        counts = Counter(event.type for event in events)
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [
            UsageCountOut(key=key, count=count) for key, count in ranked[:_TOP_EVENTS]
        ]

    def _status_mix(self, logs: list[ApiTokenRequestLog]) -> list[UsageCountOut]:
        buckets = Counter(self._status_class(row.status_code) for row in logs)
        order = ("2xx", "3xx", "4xx", "5xx", "other")
        return [UsageCountOut(key=key, count=buckets[key]) for key in order]

    def _mcp_status_mix(self, logs: list[McpToolCallLog]) -> list[UsageCountOut]:
        buckets = Counter(self._status_class(row.status_code) for row in logs)
        order = ("2xx", "3xx", "4xx", "5xx", "other")
        return [UsageCountOut(key=key, count=buckets[key]) for key in order]

    def _top_paths(self, logs: list[ApiTokenRequestLog]) -> list[UsagePathCountOut]:
        counts: Counter[tuple[str, str]] = Counter()
        for row in logs:
            counts[(row.method, self._paths.anonymize(row.path))] += 1
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [
            UsagePathCountOut(method=method, path=path, count=count)
            for (method, path), count in ranked[:_TOP_PATHS]
        ]

    def _top_tools(self, logs: list[McpToolCallLog]) -> list[UsageCountOut]:
        counts = Counter(row.tool_name for row in logs)
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [
            UsageCountOut(key=name, count=count)
            for name, count in ranked[:_TOP_TOOLS]
        ]

    @staticmethod
    def _api_request_logs(
        logs: list[ApiTokenRequestLog],
    ) -> list[ApiTokenRequestLog]:
        return [row for row in logs if not AdminUsageService._is_mcp_path(row.path)]

    @staticmethod
    def _is_mcp_path(path: str) -> bool:
        cleaned = (path or "").split("?", 1)[0]
        return cleaned == "/mcp" or cleaned.startswith("/mcp/")

    def _day_series(
        self, stamps: list[datetime], *, days: int, now: datetime
    ) -> list[UsageDayCountOut]:
        end = now.date()
        start = end - timedelta(days=days - 1)
        counts: Counter[date] = Counter()
        for stamp in stamps:
            day = stamp.date()
            if start <= day <= end:
                counts[day] += 1
        series: list[UsageDayCountOut] = []
        for offset in range(days):
            day = start + timedelta(days=offset)
            series.append(UsageDayCountOut(day=day, count=counts[day]))
        return series

    @staticmethod
    def _sorted_counts(rows: list[tuple[str, int]]) -> list[UsageCountOut]:
        return [
            UsageCountOut(key=key, count=count)
            for key, count in sorted(rows, key=lambda item: item[0])
        ]

    @staticmethod
    def _status_class(code: int) -> str:
        if 200 <= code < 300:
            return "2xx"
        if 300 <= code < 400:
            return "3xx"
        if 400 <= code < 500:
            return "4xx"
        if 500 <= code < 600:
            return "5xx"
        return "other"
