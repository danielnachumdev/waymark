from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from waymark.api.collaborators.collaborator_gateway import CollaboratorGateway
from waymark.models import User
from waymark.models.collaborator_request import (
    STATUS_ACCEPTED,
    STATUS_PENDING,
    STATUS_REJECTED,
    CollaboratorRequest,
)
from waymark.notifications import notification_dispatcher
from waymark.schemas.collaborators import (
    CollaboratorOut,
    CollaboratorRequestOut,
)


class CollaboratorService:
    """Explicit collaborator graph: request, accept, list, nicknames."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._gateway = CollaboratorGateway(db)

    def is_collaborator(self, viewer_user_id: int, other_user_id: int) -> bool:
        if viewer_user_id == other_user_id:
            return False
        return other_user_id in self._gateway.accepted_partner_ids(viewer_user_id)

    def collaborator_user_ids(self, user_id: int) -> set[int]:
        return self._gateway.accepted_partner_ids(user_id)

    def list_collaborators(
        self, user_id: int, *, query: str | None = None
    ) -> list[CollaboratorOut]:
        partner_ids = self._gateway.accepted_partner_ids(user_id)
        nicknames = self._gateway.nicknames_for_viewer(user_id, partner_ids)
        users = self._users_for_query(user_id, partner_ids, query=query)
        return [
            CollaboratorOut(
                id=u.id,
                email=u.email,
                display_name=u.display_name,
                nickname=nicknames.get(u.id),
            )
            for u in users
        ]

    def list_requests(self, user_id: int) -> list[CollaboratorRequestOut]:
        rows = self._gateway.pending_for_user(user_id)
        out: list[CollaboratorRequestOut] = []
        for row in rows:
            other_id = (
                row.addressee_user_id
                if row.requester_user_id == user_id
                else row.requester_user_id
            )
            other = self._gateway.get_user(other_id)
            if other is None:
                continue
            direction = (
                "outgoing" if row.requester_user_id == user_id else "incoming"
            )
            out.append(self._request_out(row, other, direction))
        return out

    def request_by_email(
        self, requester_user_id: int, email: str
    ) -> CollaboratorRequestOut:
        normalized = email.strip().lower()
        target = self._gateway.user_by_email(normalized)
        if target is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        if target.id == requester_user_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Cannot request collaboration with yourself",
            )
        return self._create_or_accept_pending(requester_user_id, target)

    def create_pending_from_invite(
        self, requester_user_id: int, addressee: User
    ) -> None:
        """Used when an invite with collaborator request is consumed."""
        if requester_user_id == addressee.id:
            return
        existing = self._gateway.edge_between(requester_user_id, addressee.id)
        if existing is not None and existing.status == STATUS_ACCEPTED:
            return
        if existing is not None and existing.status == STATUS_PENDING:
            return
        if existing is not None:
            self._gateway.delete_request(existing)
        row = CollaboratorRequest(
            requester_user_id=requester_user_id,
            addressee_user_id=addressee.id,
            status=STATUS_PENDING,
        )
        self._gateway.add_request(row)
        self._notify_requested(requester_user_id, addressee)
        self._db.commit()

    def accept(self, user_id: int, request_id: int) -> CollaboratorRequestOut:
        row = self._require_incoming_pending(user_id, request_id)
        row.status = STATUS_ACCEPTED
        row.responded_at = datetime.now(UTC)
        requester = self._gateway.get_user(row.requester_user_id)
        if requester is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        self._notify_accepted(user_id, requester)
        self._db.commit()
        self._db.refresh(row)
        return self._request_out(row, requester, "incoming")

    def reject(self, user_id: int, request_id: int) -> None:
        row = self._require_incoming_pending(user_id, request_id)
        row.status = STATUS_REJECTED
        row.responded_at = datetime.now(UTC)
        self._db.commit()

    def remove(self, user_id: int, other_user_id: int) -> None:
        if not self.is_collaborator(user_id, other_user_id):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Collaborator not found"
            )
        edge = self._gateway.edge_between(user_id, other_user_id)
        if edge is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Collaborator not found"
            )
        self._gateway.delete_nickname(user_id, other_user_id, commit=False)
        self._gateway.delete_nickname(other_user_id, user_id, commit=False)
        self._gateway.delete_request(edge)
        self._db.commit()

    def patch_nickname(
        self, viewer_user_id: int, collaborator_user_id: int, nickname: str | None
    ) -> CollaboratorOut:
        if not self.is_collaborator(viewer_user_id, collaborator_user_id):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Collaborator not found"
            )
        contact = self._gateway.get_user(collaborator_user_id)
        if contact is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Collaborator not found"
            )
        if nickname is None:
            self._gateway.delete_nickname(viewer_user_id, collaborator_user_id)
            return self._collaborator_out(contact, None)
        self._ensure_nickname_unique(
            viewer_user_id, collaborator_user_id, nickname
        )
        row = self._gateway.upsert_nickname(
            viewer_user_id, collaborator_user_id, nickname
        )
        return self._collaborator_out(contact, row.nickname)

    def nicknames_for_viewer(
        self, viewer_user_id: int, user_ids: set[int]
    ) -> dict[int, str]:
        partners = self._gateway.accepted_partner_ids(viewer_user_id)
        allowed = user_ids & partners
        return self._gateway.nicknames_for_viewer(viewer_user_id, allowed)

    def _create_or_accept_pending(
        self, requester_user_id: int, target: User
    ) -> CollaboratorRequestOut:
        existing = self._gateway.edge_between(requester_user_id, target.id)
        if existing is not None and existing.status == STATUS_ACCEPTED:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Already collaborators"
            )
        if (
            existing is not None
            and existing.status == STATUS_PENDING
            and existing.requester_user_id == requester_user_id
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Request already pending"
            )
        if (
            existing is not None
            and existing.status == STATUS_PENDING
            and existing.addressee_user_id == requester_user_id
        ):
            existing.status = STATUS_ACCEPTED
            existing.responded_at = datetime.now(UTC)
            self._notify_accepted(requester_user_id, target)
            self._db.commit()
            self._db.refresh(existing)
            return self._request_out(existing, target, "incoming")
        if existing is not None:
            self._gateway.delete_request(existing)
        row = CollaboratorRequest(
            requester_user_id=requester_user_id,
            addressee_user_id=target.id,
            status=STATUS_PENDING,
        )
        self._gateway.add_request(row)
        self._notify_requested(requester_user_id, target)
        self._db.commit()
        self._db.refresh(row)
        return self._request_out(row, target, "outgoing")

    def _require_incoming_pending(
        self, user_id: int, request_id: int
    ) -> CollaboratorRequest:
        row = self._gateway.get_request(request_id)
        if (
            row is None
            or row.status != STATUS_PENDING
            or row.addressee_user_id != user_id
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
        return row

    def _notify_requested(self, requester_user_id: int, target: User) -> None:
        requester = self._gateway.get_user(requester_user_id)
        name = requester.display_name if requester else "Someone"
        notification_dispatcher(self._db).notify_user(
            user_id=target.id,
            actor_user_id=requester_user_id,
            kind="collaborator_requested",
            title=f"{name} wants to collaborate",
            body=f"{name} sent you a collaborator request.",
            payload={
                "requester_user_id": requester_user_id,
                "email": requester.email if requester else None,
            },
        )

    def _notify_accepted(self, acceptor_user_id: int, requester: User) -> None:
        acceptor = self._gateway.get_user(acceptor_user_id)
        name = acceptor.display_name if acceptor else "Someone"
        notification_dispatcher(self._db).notify_user(
            user_id=requester.id,
            actor_user_id=acceptor_user_id,
            kind="collaborator_accepted",
            title=f"{name} accepted your collaborator request",
            body=f"You and {name} are now collaborators.",
            payload={
                "user_id": acceptor_user_id,
                "email": acceptor.email if acceptor else None,
            },
        )

    def _users_for_query(
        self,
        viewer_user_id: int,
        partner_ids: set[int],
        *,
        query: str | None,
    ) -> list[User]:
        needle = (query or "").strip()
        if not needle:
            return self._gateway.users_by_ids(partner_ids, query=None)
        by_profile = {
            u.id: u
            for u in self._gateway.users_by_ids(partner_ids, query=needle)
        }
        nick_hits = self._gateway.contact_ids_matching_nickname(
            viewer_user_id, partner_ids, needle
        )
        missing = nick_hits - by_profile.keys()
        if missing:
            for user in self._gateway.users_by_ids(missing, query=None):
                by_profile[user.id] = user
        users = list(by_profile.values())
        users.sort(key=lambda u: (u.display_name.lower(), u.id))
        return users

    def _ensure_nickname_unique(
        self, viewer_user_id: int, collaborator_user_id: int, nickname: str
    ) -> None:
        conflict = self._gateway.find_nickname_conflict(
            viewer_user_id,
            nickname.lower(),
            except_contact_user_id=collaborator_user_id,
        )
        if conflict is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Nickname already used for another collaborator",
            )

    @staticmethod
    def _collaborator_out(user: User, nickname: str | None) -> CollaboratorOut:
        return CollaboratorOut(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            nickname=nickname,
        )

    @staticmethod
    def _request_out(
        row: CollaboratorRequest, other: User, direction: str
    ) -> CollaboratorRequestOut:
        return CollaboratorRequestOut(
            id=row.id,
            direction=direction,
            status=row.status,
            user_id=other.id,
            email=other.email,
            display_name=other.display_name,
            created_at=row.created_at,
            responded_at=row.responded_at,
        )
