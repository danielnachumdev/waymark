"""Open a DB session and resolve the MCP Bearer principal."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, TypeVar

from fastapi import HTTPException, status
from mcp.server.auth.middleware.auth_context import get_access_token
from sqlalchemy.orm import Session

from waymark.auth.principal import Principal
from waymark.auth.rbac.rbac_service import RbacService
from waymark.db.database import database
from waymark.models import ApiToken, User

T = TypeVar("T")


class PrincipalSession:
    """DB-backed principal for one MCP tool call."""

    def __init__(self, db: Session, principal: Principal) -> None:
        self.db = db
        self.principal = principal

    def require(self, permission: str) -> Principal:
        if not RbacService(self.db).principal_has_permission(
            self.principal, permission
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"Missing permission: {permission}",
            )
        return self.principal


@contextmanager
def principal_session() -> Generator[PrincipalSession, None, None]:
    access = get_access_token()
    if access is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    claims = access.claims or {}
    token_id = claims.get("token_id")
    user_id = claims.get("user_id")
    if not isinstance(token_id, int) or not isinstance(user_id, int):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token claims")
    db = database.session()
    try:
        user = db.get(User, user_id)
        token = db.get(ApiToken, token_id)
        if user is None or token is None or token.revoked_at is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token no longer valid")
        yield PrincipalSession(db, Principal(user=user, token=token))
    finally:
        db.close()


def with_principal(
    permission: str | None,
    fn: Callable[[PrincipalSession], Any],
) -> Any:
    with principal_session() as session:
        if permission is not None:
            session.require(permission)
        return fn(session)
