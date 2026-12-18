"""Instance-wide anonymized usage. No user, token, task, IP, or UA identity."""

from datetime import date, datetime

from pydantic import BaseModel, Field


class UsageCountOut(BaseModel):
    key: str
    count: int


class UsageDayCountOut(BaseModel):
    day: date
    count: int


class UsagePathCountOut(BaseModel):
    method: str
    path: str
    count: int


class UsageRoleAssignmentOut(BaseModel):
    role_name: str
    global_count: int
    task_count: int


class AdminUsageOut(BaseModel):
    """Aggregate workspace usage. Identity fields are omitted on purpose."""

    privacy_note: str = Field(
        default=(
            "Counts are instance-wide. User names, emails, token names, "
            "task titles, IPs, and user agents are omitted."
        )
    )
    window_days: int
    generated_at: datetime
    users_count: int
    roles_count: int
    custom_roles_count: int
    global_memberships_count: int
    task_memberships_count: int
    memberships_by_role: list[UsageRoleAssignmentOut]
    tokens_active: int
    tokens_revoked: int
    tasks_total: int
    tasks_archived: int
    tasks_by_status: list[UsageCountOut]
    completions_in_window: int
    comments_in_window: int
    events_in_window: int
    events_by_type: list[UsageCountOut]
    human_events_in_window: int
    agent_events_in_window: int
    claims_active: int
    claims_expired: int
    api_requests_in_window: int
    api_status_mix: list[UsageCountOut]
    api_top_paths: list[UsagePathCountOut]
    requests_by_day: list[UsageDayCountOut]
    mcp_calls_in_window: int
    mcp_status_mix: list[UsageCountOut]
    mcp_top_tools: list[UsageCountOut]
    mcp_calls_by_day: list[UsageDayCountOut]
    completions_by_day: list[UsageDayCountOut]
    artifacts_count: int
    artifact_bytes: int
    artifacts_by_kind: list[UsageCountOut]
    push_subscriptions_count: int
    webhooks_count: int
    invites_open: int
    invites_consumed: int
