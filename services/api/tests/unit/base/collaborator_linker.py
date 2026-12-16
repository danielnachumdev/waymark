"""Seed accepted collaborator edges for tests."""

from datetime import UTC, datetime

from sqlalchemy import select

from waymark.db import database
from waymark.models import User
from waymark.models.collaborator_request import (
    STATUS_ACCEPTED,
    CollaboratorRequest,
)


class CollaboratorLinker:
    """Insert or accept a collaborator request between two users."""

    def link(self, *, owner_user_id: int, contact: User) -> None:
        other_user_id = contact.id
        db = database.SessionLocal()
        try:
            existing = db.scalar(
                select(CollaboratorRequest).where(
                    (
                        (CollaboratorRequest.requester_user_id == owner_user_id)
                        & (CollaboratorRequest.addressee_user_id == other_user_id)
                    )
                    | (
                        (CollaboratorRequest.requester_user_id == other_user_id)
                        & (CollaboratorRequest.addressee_user_id == owner_user_id)
                    )
                )
            )
            if existing is not None:
                existing.status = STATUS_ACCEPTED
                existing.responded_at = datetime.now(UTC)
            else:
                db.add(
                    CollaboratorRequest(
                        requester_user_id=owner_user_id,
                        addressee_user_id=other_user_id,
                        status=STATUS_ACCEPTED,
                        responded_at=datetime.now(UTC),
                    )
                )
            db.commit()
        finally:
            db.close()
