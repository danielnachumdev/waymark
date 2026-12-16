"""HTTP routers."""

from waymark.api.admin import (
    admin_access_api,
    admin_backup_api,
    admin_storage_api,
    admin_usage_api,
)
from waymark.api.artifacts import artifacts_api
from waymark.api.auth import auth_api
from waymark.api.calendar_feeds import me_calendar_feed_api, public_calendar_feed_api
from waymark.api.collaborators import collaborators_api
from waymark.api.invites import invites_api
from waymark.api.me_stats import me_stats_api
from waymark.api.notifications import notifications_api
from waymark.api.preferences import preferences_api
from waymark.api.push_subscriptions import push_subscriptions_api
from waymark.api.saved_views import saved_views_api
from waymark.api.task_activity import task_activity_api
from waymark.api.task_comments import task_comments_api
from waymark.api.task_external_shares import (
    public_external_shares_api,
    task_external_shares_api,
)
from waymark.api.task_shares import task_shares_api
from waymark.api.task_watches import task_watches_api
from waymark.api.tasks import tasks_api
from waymark.api.tokens import tokens_api
from waymark.api.version import version_api
from waymark.api.webhooks import webhooks_api

__all__ = [
    "admin_access_api",
    "admin_backup_api",
    "admin_storage_api",
    "admin_usage_api",
    "artifacts_api",
    "auth_api",
    "collaborators_api",
    "invites_api",
    "me_calendar_feed_api",
    "me_stats_api",
    "notifications_api",
    "preferences_api",
    "public_calendar_feed_api",
    "public_external_shares_api",
    "push_subscriptions_api",
    "saved_views_api",
    "task_activity_api",
    "task_comments_api",
    "task_external_shares_api",
    "task_shares_api",
    "task_watches_api",
    "tasks_api",
    "tokens_api",
    "version_api",
    "webhooks_api",
]
