from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.auth.principal import Principal
from waymark.models import PushSubscription
from waymark.push.push_subscription_gateway import PushSubscriptionGateway
from waymark.push.vapid_key_store import VapidKeyStore, vapid_key_store
from waymark.schemas.push import (
    PushSubscriptionIn,
    PushSubscriptionOut,
    VapidPublicKeyOut,
)


class PushSubscriptionService:
    """Create, list, and delete the caller's Web Push subscriptions."""

    def __init__(
        self,
        db: Session,
        *,
        keys: VapidKeyStore | None = None,
    ) -> None:
        self._db = db
        self._gateway = PushSubscriptionGateway(db)
        self._keys = keys or vapid_key_store

    def vapid_public_key(self) -> VapidPublicKeyOut:
        return VapidPublicKeyOut(public_key=self._keys.public_key())

    def list_subscriptions(self, principal: Principal) -> list[PushSubscriptionOut]:
        rows = self._gateway.list_for_user(principal.user_id)
        return [PushSubscriptionOut.model_validate(row) for row in rows]

    def upsert(
        self, principal: Principal, body: PushSubscriptionIn
    ) -> PushSubscriptionOut:
        existing = self._gateway.get_by_endpoint(body.endpoint)
        now = datetime.now(UTC)
        if existing is not None:
            if existing.user_id != principal.user_id:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Push subscription endpoint is already registered",
                )
            existing.p256dh = body.keys.p256dh
            existing.auth = body.keys.auth
            existing.user_agent = body.user_agent
            existing.updated_at = now
            self._db.commit()
            self._db.refresh(existing)
            return PushSubscriptionOut.model_validate(existing)
        row = PushSubscription(
            user_id=principal.user_id,
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            user_agent=body.user_agent,
            updated_at=now,
        )
        self._gateway.add(row)
        self._db.commit()
        self._db.refresh(row)
        return PushSubscriptionOut.model_validate(row)

    def delete(self, principal: Principal, subscription_id: int) -> None:
        row = self._gateway.get_for_user(principal.user_id, subscription_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Push subscription not found")
        self._gateway.delete(row)
        self._db.commit()

    def delete_by_endpoint(self, principal: Principal, endpoint: str) -> None:
        row = self._gateway.get_by_endpoint(endpoint.strip())
        if row is None or row.user_id != principal.user_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Push subscription not found")
        self._gateway.delete(row)
        self._db.commit()
