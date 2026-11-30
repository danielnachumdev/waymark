import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from waymark.api.preferences.preferences_codec import PreferencesCodec
from waymark.models import Notification, PushSubscription, Task, User
from waymark.push.push_subscription_gateway import PushSubscriptionGateway
from waymark.push.web_push_gateway import WebPushGateway
from waymark.schemas.notifications import DEFAULT_NOTIFICATION_KINDS

logger = logging.getLogger(__name__)


class PushDeliveryService:
    """Best-effort Web Push fan-out for in-app notification rows."""

    def __init__(
        self,
        db: Session,
        *,
        http: WebPushGateway | None = None,
        codec: PreferencesCodec | None = None,
    ) -> None:
        self._db = db
        self._subs = PushSubscriptionGateway(db)
        self._http = http or WebPushGateway()
        self._codec = codec or PreferencesCodec()

    def deliver_for_notifications(self, rows: list[Notification]) -> None:
        if not rows:
            return
        try:
            self._deliver(rows)
        except Exception:
            logger.exception("push dispatch failed for %s notifications", len(rows))

    def _deliver(self, rows: list[Notification]) -> None:
        user_ids = sorted({row.user_id for row in rows})
        prefs_by_user = self._push_kinds_by_user(user_ids)
        subs_by_user = self._subs_by_user(user_ids)
        public_ids = self._task_public_ids(
            [row.task_id for row in rows if row.task_id is not None]
        )
        stale: list[PushSubscription] = []
        for row in rows:
            allowed = prefs_by_user.get(row.user_id)
            if allowed is None or row.kind not in allowed:
                continue
            payload = self._payload_for(row, public_ids)
            for sub in subs_by_user.get(row.user_id, []):
                if self._send(sub, payload):
                    stale.append(sub)
        for sub in stale:
            self._subs.delete(sub)

    def _push_kinds_by_user(self, user_ids: list[int]) -> dict[int, frozenset[str]]:
        if not user_ids:
            return {}
        users = self._db.scalars(select(User).where(User.id.in_(user_ids))).all()
        defaults = frozenset(DEFAULT_NOTIFICATION_KINDS)
        out: dict[int, frozenset[str]] = {}
        for user in users:
            prefs = self._codec.decode(user.preferences_json)
            if prefs.push_notification_kinds is None:
                out[user.id] = defaults
            else:
                out[user.id] = frozenset(prefs.push_notification_kinds)
        return out

    def _subs_by_user(
        self, user_ids: list[int]
    ) -> dict[int, list[PushSubscription]]:
        grouped: dict[int, list[PushSubscription]] = {uid: [] for uid in user_ids}
        for sub in self._subs.list_for_users(user_ids):
            grouped.setdefault(sub.user_id, []).append(sub)
        return grouped

    def _task_public_ids(self, task_ids: list[int]) -> dict[int, str]:
        unique = sorted(set(task_ids))
        if not unique:
            return {}
        tasks = self._db.scalars(select(Task).where(Task.id.in_(unique))).all()
        return {task.id: task.public_id for task in tasks}

    def _payload_for(
        self, row: Notification, public_ids: dict[int, str]
    ) -> dict[str, Any]:
        path = "/notifications"
        if row.task_id is not None:
            public_id = public_ids.get(row.task_id)
            if public_id:
                path = f"/tasks/{public_id}"
        return {
            "title": row.title,
            "body": row.body or "",
            "url": path,
            "kind": row.kind,
            "notification_id": row.id,
        }

    def _send(self, sub: PushSubscription, payload: dict[str, Any]) -> bool:
        """Return True when the subscription should be pruned (gone/invalid)."""
        try:
            status = self._http.post(
                endpoint=sub.endpoint,
                p256dh=sub.p256dh,
                auth=sub.auth,
                payload=json.dumps(payload, separators=(",", ":")),
            )
        except Exception:
            logger.exception(
                "push send failed subscription_id=%s endpoint=%s",
                sub.id,
                sub.endpoint[:64],
            )
            return False
        if status in {404, 410}:
            logger.info(
                "push subscription gone subscription_id=%s status=%s",
                sub.id,
                status,
            )
            return True
        if status >= 400:
            logger.warning(
                "push send non-2xx subscription_id=%s status=%s",
                sub.id,
                status,
            )
        return False
