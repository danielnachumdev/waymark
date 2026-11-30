from fastapi import APIRouter, Request, status

from waymark.auth import AuthenticatedPrincipal
from waymark.db import DbSession
from waymark.push import PushSubscriptionService
from waymark.schemas.push import (
    PushSubscriptionIn,
    PushSubscriptionOut,
    VapidPublicKeyOut,
)


class PushSubscriptionsApi:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/me/push", tags=["push"])
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "/vapid-public-key",
            self.vapid_public_key,
            methods=["GET"],
            response_model=VapidPublicKeyOut,
        )
        self.router.add_api_route(
            "/subscriptions",
            self.list_subscriptions,
            methods=["GET"],
            response_model=list[PushSubscriptionOut],
        )
        self.router.add_api_route(
            "/subscriptions",
            self.upsert,
            methods=["POST"],
            response_model=PushSubscriptionOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/subscriptions/{subscription_id}",
            self.delete,
            methods=["DELETE"],
            status_code=status.HTTP_204_NO_CONTENT,
        )

    def vapid_public_key(
        self, db: DbSession, principal: AuthenticatedPrincipal
    ) -> VapidPublicKeyOut:
        return PushSubscriptionService(db).vapid_public_key()

    def list_subscriptions(
        self, db: DbSession, principal: AuthenticatedPrincipal
    ) -> list[PushSubscriptionOut]:
        return PushSubscriptionService(db).list_subscriptions(principal)

    def upsert(
        self,
        body: PushSubscriptionIn,
        request: Request,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> PushSubscriptionOut:
        if body.user_agent is None:
            ua = request.headers.get("user-agent")
            if ua:
                body = body.model_copy(update={"user_agent": ua[:512]})
        return PushSubscriptionService(db).upsert(principal, body)

    def delete(
        self,
        subscription_id: int,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> None:
        PushSubscriptionService(db).delete(principal, subscription_id)


push_subscriptions_api = PushSubscriptionsApi()
