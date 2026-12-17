from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from waymark.models import PasswordResetToken


class PasswordResetGateway:
    """Raw persistence for password reset tokens."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, row: PasswordResetToken) -> PasswordResetToken:
        self._db.add(row)
        self._db.flush()
        return row

    def by_token_hash(self, token_hash: str) -> PasswordResetToken | None:
        return self._db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash
            )
        )

    def delete_unused_for_user(self, user_id: int) -> None:
        self._db.execute(
            delete(PasswordResetToken).where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.consumed_at.is_(None),
            )
        )
