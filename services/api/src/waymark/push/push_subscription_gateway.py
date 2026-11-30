from sqlalchemy import select
from sqlalchemy.orm import Session

from waymark.models import PushSubscription


class PushSubscriptionGateway:
    """Raw push_subscriptions table access."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def list_for_user(self, user_id: int) -> list[PushSubscription]:
        return list(
            self._db.scalars(
                select(PushSubscription)
                .where(PushSubscription.user_id == user_id)
                .order_by(PushSubscription.id.desc())
            ).all()
        )

    def list_for_users(self, user_ids: list[int]) -> list[PushSubscription]:
        if not user_ids:
            return []
        return list(
            self._db.scalars(
                select(PushSubscription).where(PushSubscription.user_id.in_(user_ids))
            ).all()
        )

    def get_by_endpoint(self, endpoint: str) -> PushSubscription | None:
        return self._db.scalar(
            select(PushSubscription).where(PushSubscription.endpoint == endpoint)
        )

    def get_for_user(self, user_id: int, subscription_id: int) -> PushSubscription | None:
        return self._db.scalar(
            select(PushSubscription).where(
                PushSubscription.id == subscription_id,
                PushSubscription.user_id == user_id,
            )
        )

    def add(self, row: PushSubscription) -> PushSubscription:
        self._db.add(row)
        self._db.flush()
        return row

    def delete(self, row: PushSubscription) -> None:
        self._db.delete(row)
        self._db.flush()
