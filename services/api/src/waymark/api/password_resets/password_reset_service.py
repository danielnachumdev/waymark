import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.password_resets.password_reset_gateway import PasswordResetGateway
from waymark.auth.principal import Principal
from waymark.models import PasswordResetToken, User
from waymark.schemas.password_resets import (
    PasswordResetCreatedOut,
    PasswordResetPreviewOut,
)
from waymark.security import api_token_hasher, password_hasher, password_policy

RESET_TTL = timedelta(hours=24)


class PasswordResetService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._gateway = PasswordResetGateway(db)

    def mint(self, principal: Principal, user_id: int) -> PasswordResetCreatedOut:
        user = self._require_user(user_id)
        self._gateway.delete_unused_for_user(user.id)
        raw = secrets.token_urlsafe(32)
        row = PasswordResetToken(
            user_id=user.id,
            created_by_user_id=principal.user_id,
            token_hash=api_token_hasher.hash(raw),
            expires_at=datetime.now(UTC) + RESET_TTL,
        )
        self._gateway.add(row)
        self._db.commit()
        self._db.refresh(row)
        return PasswordResetCreatedOut(
            id=row.id,
            user_id=row.user_id,
            expires_at=row.expires_at,
            created_at=row.created_at,
            token=raw,
            reset_path=f"/reset-password?token={raw}",
        )

    def preview(self, raw_token: str) -> PasswordResetPreviewOut:
        row = self._usable_token(raw_token)
        user = self._require_user(row.user_id)
        return PasswordResetPreviewOut(
            valid=True,
            email=user.email,
            expires_at=row.expires_at,
        )

    def complete(self, *, token: str, password: str) -> User:
        row = self._usable_token(token)
        user = self._require_user(row.user_id)
        email = user.email or ""
        password_policy.validate(password, email=email)
        user.password_hash = password_hasher.hash(password)
        row.consumed_at = datetime.now(UTC)
        self._db.commit()
        self._db.refresh(user)
        return user

    def _usable_token(self, raw_token: str) -> PasswordResetToken:
        row = self._gateway.by_token_hash(api_token_hasher.hash(raw_token))
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Reset token not found")
        if row.consumed_at is not None:
            raise HTTPException(status.HTTP_410_GONE, "Reset token already used")
        if row.expires_at <= datetime.now(UTC):
            raise HTTPException(status.HTTP_410_GONE, "Reset token expired")
        return row

    def _require_user(self, user_id: int) -> User:
        user = self._db.get(User, user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        return user
