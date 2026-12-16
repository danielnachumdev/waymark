from fastapi import APIRouter, Query, Response, status

from waymark.api.collaborators.collaborator_service import CollaboratorService
from waymark.auth import AuthenticatedPrincipal
from waymark.db import DbSession
from waymark.schemas.collaborators import (
    CollaboratorNicknamePatch,
    CollaboratorOut,
    CollaboratorRequestCreate,
    CollaboratorRequestOut,
)


class CollaboratorsApi:
    def __init__(self) -> None:
        self.router = APIRouter(
            prefix="/api/me/collaborators", tags=["collaborators"]
        )
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_api_route(
            "",
            self.list_collaborators,
            methods=["GET"],
            response_model=list[CollaboratorOut],
        )
        self.router.add_api_route(
            "/requests",
            self.list_requests,
            methods=["GET"],
            response_model=list[CollaboratorRequestOut],
        )
        self.router.add_api_route(
            "/requests",
            self.create_request,
            methods=["POST"],
            response_model=CollaboratorRequestOut,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/requests/{request_id}/accept",
            self.accept_request,
            methods=["POST"],
            response_model=CollaboratorRequestOut,
        )
        self.router.add_api_route(
            "/requests/{request_id}/reject",
            self.reject_request,
            methods=["POST"],
            status_code=status.HTTP_204_NO_CONTENT,
            response_class=Response,
        )
        self.router.add_api_route(
            "/{user_id}",
            self.patch_collaborator,
            methods=["PATCH"],
            response_model=CollaboratorOut,
        )
        self.router.add_api_route(
            "/{user_id}",
            self.remove_collaborator,
            methods=["DELETE"],
            status_code=status.HTTP_204_NO_CONTENT,
            response_class=Response,
        )

    def list_collaborators(
        self,
        db: DbSession,
        principal: AuthenticatedPrincipal,
        q: str | None = Query(default=None, max_length=200),
    ) -> list[CollaboratorOut]:
        return CollaboratorService(db).list_collaborators(
            principal.user_id, query=q
        )

    def list_requests(
        self,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> list[CollaboratorRequestOut]:
        return CollaboratorService(db).list_requests(principal.user_id)

    def create_request(
        self,
        body: CollaboratorRequestCreate,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> CollaboratorRequestOut:
        return CollaboratorService(db).request_by_email(
            principal.user_id, body.email
        )

    def accept_request(
        self,
        request_id: int,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> CollaboratorRequestOut:
        return CollaboratorService(db).accept(principal.user_id, request_id)

    def reject_request(
        self,
        request_id: int,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> None:
        CollaboratorService(db).reject(principal.user_id, request_id)

    def patch_collaborator(
        self,
        user_id: int,
        body: CollaboratorNicknamePatch,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> CollaboratorOut:
        return CollaboratorService(db).patch_nickname(
            principal.user_id, user_id, body.nickname
        )

    def remove_collaborator(
        self,
        user_id: int,
        db: DbSession,
        principal: AuthenticatedPrincipal,
    ) -> None:
        CollaboratorService(db).remove(principal.user_id, user_id)


collaborators_api = CollaboratorsApi()
