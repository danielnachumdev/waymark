from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from waymark.models import ContactNickname, User
from waymark.models.collaborator_request import (
    STATUS_ACCEPTED,
    STATUS_PENDING,
    CollaboratorRequest,
)


class CollaboratorGateway:
    """Raw queries for collaborator requests and nicknames."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_user(self, user_id: int) -> User | None:
        return self._db.get(User, user_id)

    def user_by_email(self, email: str) -> User | None:
        return self._db.scalar(
            select(User).where(User.email == email.strip().lower())
        )

    def accepted_partner_ids(self, user_id: int) -> set[int]:
        rows = self._db.scalars(
            select(CollaboratorRequest).where(
                CollaboratorRequest.status == STATUS_ACCEPTED,
                or_(
                    CollaboratorRequest.requester_user_id == user_id,
                    CollaboratorRequest.addressee_user_id == user_id,
                ),
            )
        ).all()
        partners: set[int] = set()
        for row in rows:
            other = (
                row.addressee_user_id
                if row.requester_user_id == user_id
                else row.requester_user_id
            )
            partners.add(other)
        return partners

    def edge_between(
        self, user_a: int, user_b: int
    ) -> CollaboratorRequest | None:
        return self._db.scalar(
            select(CollaboratorRequest).where(
                or_(
                    (
                        CollaboratorRequest.requester_user_id == user_a
                    )
                    & (CollaboratorRequest.addressee_user_id == user_b),
                    (
                        CollaboratorRequest.requester_user_id == user_b
                    )
                    & (CollaboratorRequest.addressee_user_id == user_a),
                )
            )
        )

    def pending_for_user(self, user_id: int) -> list[CollaboratorRequest]:
        return list(
            self._db.scalars(
                select(CollaboratorRequest)
                .where(
                    CollaboratorRequest.status == STATUS_PENDING,
                    or_(
                        CollaboratorRequest.requester_user_id == user_id,
                        CollaboratorRequest.addressee_user_id == user_id,
                    ),
                )
                .order_by(CollaboratorRequest.id.asc())
            ).all()
        )

    def get_request(self, request_id: int) -> CollaboratorRequest | None:
        return self._db.get(CollaboratorRequest, request_id)

    def add_request(self, row: CollaboratorRequest) -> CollaboratorRequest:
        self._db.add(row)
        self._db.flush()
        return row

    def delete_request(self, row: CollaboratorRequest) -> None:
        self._db.delete(row)
        self._db.flush()

    def users_by_ids(
        self, user_ids: set[int], *, query: str | None
    ) -> list[User]:
        if not user_ids:
            return []
        stmt = select(User).where(User.id.in_(user_ids))
        needle = (query or "").strip()
        if needle:
            pattern = f"%{needle}%"
            stmt = stmt.where(
                or_(
                    User.email.ilike(pattern),
                    User.display_name.ilike(pattern),
                )
            )
        stmt = stmt.order_by(User.display_name.asc(), User.id.asc())
        return list(self._db.scalars(stmt).all())

    def nicknames_for_viewer(
        self, viewer_user_id: int, contact_ids: set[int]
    ) -> dict[int, str]:
        if not contact_ids:
            return {}
        rows = self._db.scalars(
            select(ContactNickname).where(
                ContactNickname.viewer_user_id == viewer_user_id,
                ContactNickname.contact_user_id.in_(contact_ids),
            )
        ).all()
        return {row.contact_user_id: row.nickname for row in rows}

    def contact_ids_matching_nickname(
        self, viewer_user_id: int, contact_ids: set[int], query: str
    ) -> set[int]:
        if not contact_ids or not query.strip():
            return set()
        pattern = f"%{query.strip()}%"
        return set(
            self._db.scalars(
                select(ContactNickname.contact_user_id).where(
                    ContactNickname.viewer_user_id == viewer_user_id,
                    ContactNickname.contact_user_id.in_(contact_ids),
                    ContactNickname.nickname.ilike(pattern),
                )
            ).all()
        )

    def get_nickname_edge(
        self, viewer_user_id: int, contact_user_id: int
    ) -> ContactNickname | None:
        return self._db.scalar(
            select(ContactNickname).where(
                ContactNickname.viewer_user_id == viewer_user_id,
                ContactNickname.contact_user_id == contact_user_id,
            )
        )

    def find_nickname_conflict(
        self,
        viewer_user_id: int,
        nickname_normalized: str,
        *,
        except_contact_user_id: int,
    ) -> ContactNickname | None:
        return self._db.scalar(
            select(ContactNickname).where(
                ContactNickname.viewer_user_id == viewer_user_id,
                ContactNickname.nickname_normalized == nickname_normalized,
                ContactNickname.contact_user_id != except_contact_user_id,
            )
        )

    def upsert_nickname(
        self, viewer_user_id: int, contact_user_id: int, nickname: str
    ) -> ContactNickname:
        row = self.get_nickname_edge(viewer_user_id, contact_user_id)
        normalized = nickname.lower()
        if row is None:
            row = ContactNickname(
                viewer_user_id=viewer_user_id,
                contact_user_id=contact_user_id,
                nickname=nickname,
                nickname_normalized=normalized,
            )
            self._db.add(row)
        else:
            row.nickname = nickname
            row.nickname_normalized = normalized
        self._db.commit()
        self._db.refresh(row)
        return row

    def delete_nickname(
        self, viewer_user_id: int, contact_user_id: int, *, commit: bool = True
    ) -> None:
        row = self.get_nickname_edge(viewer_user_id, contact_user_id)
        if row is None:
            return
        self._db.delete(row)
        if commit:
            self._db.commit()
        else:
            self._db.flush()
