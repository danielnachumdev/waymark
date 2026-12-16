from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from waymark.db import Base, UTCDateTime

STATUS_PENDING = "pending"
STATUS_ACCEPTED = "accepted"
STATUS_REJECTED = "rejected"


class CollaboratorRequest(Base):
    """Collaborator request / accepted edge between two users.

    An accepted row is bidirectional for eligibility checks regardless of
    which side was requester vs addressee.
    """

    __tablename__ = "collaborator_requests"
    __table_args__ = (
        UniqueConstraint(
            "requester_user_id",
            "addressee_user_id",
            name="uq_collaborator_request_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requester_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    addressee_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    # pending | accepted | rejected
    status: Mapped[str] = mapped_column(String(20), default=STATUS_PENDING)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )
    responded_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
