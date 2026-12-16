"""Validate Waymark API tokens for Streamable HTTP MCP."""

from datetime import UTC, datetime

from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy import select

from waymark.db.database import database
from waymark.models import ApiToken, User
from waymark.security import api_token_hasher


class WaymarkApiTokenVerifier:
    """TokenVerifier that accepts existing Waymark Bearer API tokens."""

    async def verify_token(self, token: str) -> AccessToken | None:
        raw = token.strip()
        if not raw:
            return None
        db = database.session()
        try:
            row = db.scalar(
                select(ApiToken).where(
                    ApiToken.token_hash == api_token_hasher.hash(raw),
                    ApiToken.revoked_at.is_(None),
                )
            )
            if row is None:
                return None
            user = db.get(User, row.user_id)
            if user is None:
                return None
            row.last_used_at = datetime.now(UTC)
            db.commit()
            return AccessToken(
                token=raw,
                client_id=f"waymark-token:{row.id}",
                scopes=[],
                claims={
                    "token_id": row.id,
                    "user_id": user.id,
                    "email": user.email,
                },
            )
        finally:
            db.close()


def token_verifier() -> TokenVerifier:
    return WaymarkApiTokenVerifier()
