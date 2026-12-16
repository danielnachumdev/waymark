from sqlalchemy import select

from tests.unit.base import ApiTestCase
from waymark.models import Notification, PushSubscription, User
from waymark.push.push_delivery_service import PushDeliveryService
from waymark.schemas.notifications import DEFAULT_NOTIFICATION_KINDS


class _FakeHttp:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def post(self, **kwargs):
        self.calls.append(kwargs)
        return 201


class TestPushDelivery(ApiTestCase):
    def test_push_delivery_respects_kinds_and_sends(
        self, tmp_path, monkeypatch
    ) -> None:
        self.boot_client(tmp_path, monkeypatch)
        self.bootstrap_owner()
        self.http.patch(
            "/api/me/preferences",
            json={"push_notification_kinds": ["mentioned"]},
        )

        db = self.open_db()
        http = _FakeHttp()
        try:
            user = db.scalar(select(User).where(User.email == self.default_email))
            assert user is not None
            db.add(
                PushSubscription(
                    user_id=user.id,
                    endpoint="https://push.example.com/sub/1",
                    p256dh="BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlGSi21A",
                    auth="tBHItJI5svbpez7KI4CCXg",
                )
            )
            row_ok = Notification(
                user_id=user.id,
                task_id=None,
                kind="mentioned",
                title="You were mentioned",
                body="hi",
                actor_user_id=user.id,
            )
            row_skip = Notification(
                user_id=user.id,
                task_id=None,
                kind="claimed",
                title="Claimed",
                body=None,
                actor_user_id=user.id,
            )
            db.add_all([row_ok, row_skip])
            db.flush()
            PushDeliveryService(db, http=http).deliver_for_notifications(
                [row_ok, row_skip]
            )
            db.commit()
        finally:
            db.close()

        assert len(http.calls) == 1
        assert '"kind":"mentioned"' in http.calls[0]["payload"]


def test_default_push_kinds_exclude_claim_noise() -> None:
    assert "mentioned" in DEFAULT_NOTIFICATION_KINDS
    assert "claimed" not in DEFAULT_NOTIFICATION_KINDS