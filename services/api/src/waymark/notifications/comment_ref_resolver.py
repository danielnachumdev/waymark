import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from waymark.api.collaborators.collaborator_service import CollaboratorService
from waymark.auth.principal import Principal
from waymark.auth.task_access_service import TaskAccessService
from waymark.models import Artifact, Membership, Task, TaskComment, User
from waymark.notifications.comment_ref_parser import CommentRefParser, RawCommentToken


class CommentRefResolver:
    """Resolve and validate comment shorthand refs for a task."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._parser = CommentRefParser()
        self._access = TaskAccessService(db)
        self._collaborators = CollaboratorService(db)

    def resolve(
        self,
        *,
        principal: Principal,
        task: Task,
        text: str,
        strict: bool = True,
    ) -> list[dict[str, Any]]:
        tokens = self._parser.parse(text)
        if not tokens:
            return []
        people = self._mention_candidates(principal, task)
        nicknames = self._collaborators.nicknames_for_viewer(
            principal.user_id, {user.id for user in people}
        )
        refs: list[dict[str, Any]] = []
        for token in tokens:
            try:
                refs.append(
                    self._resolve_token(principal, task, people, nicknames, token)
                )
            except HTTPException:
                if strict:
                    raise
        return refs

    @staticmethod
    def load_refs(refs_json: str | None) -> list[dict[str, Any]]:
        if not refs_json:
            return []
        try:
            raw = json.loads(refs_json)
        except json.JSONDecodeError:
            return []
        return raw if isinstance(raw, list) else []

    def project_for_viewer(
        self, principal: Principal, refs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Scrub stored refs so viewers never see titles/ids they cannot open."""
        return [self._project_ref(principal, ref) for ref in refs]

    def mentionable_users(self, principal: Principal, task: Task) -> list[User]:
        return self._mention_candidates(principal, task)

    def nicknames_for_viewer(
        self, viewer_user_id: int, user_ids: set[int]
    ) -> dict[int, str]:
        return self._collaborators.nicknames_for_viewer(viewer_user_id, user_ids)

    def email_visible_to(
        self, viewer_user_id: int, subject_user_id: int
    ) -> bool:
        return self._collaborators.is_collaborator(
            viewer_user_id, subject_user_id
        )

    def _mention_candidates(self, principal: Principal, task: Task) -> list[User]:
        on_task = self._people_on_task(task)
        merged_ids = {user.id for user in on_task}
        merged_ids.discard(principal.user_id)
        if not merged_ids:
            return []
        users = list(
            self._db.scalars(
                select(User).where(User.id.in_(merged_ids)).order_by(
                    User.display_name.asc(), User.id.asc()
                )
            ).all()
        )
        return users

    def _resolve_token(
        self,
        principal: Principal,
        task: Task,
        people: list[User],
        nicknames: dict[int, str],
        token: RawCommentToken,
    ) -> dict[str, Any]:
        if token.kind == "user":
            return self._resolve_user(people, nicknames, token)
        if token.kind == "task":
            return self._resolve_task(principal, token)
        if token.kind == "artifact":
            return self._resolve_artifact(task, token)
        return self._resolve_comment(task, token)

    def _project_ref(
        self, principal: Principal, ref: dict[str, Any]
    ) -> dict[str, Any]:
        if ref.get("kind") == "user":
            return self._project_user_ref(principal, ref)
        if ref.get("kind") != "task":
            return ref
        public_id = ref.get("task_id")
        if not isinstance(public_id, str) or not public_id:
            return self._private_task_ref(ref)
        target = self._db.scalar(select(Task).where(Task.public_id == public_id))
        if target is None:
            return self._span_only_task_ref(ref)
        if not self._access.may_access(principal, target, "tasks:read"):
            return self._private_task_ref(ref)
        number = self._viewer_number(principal.user_id, target)
        return {
            "kind": "task",
            "raw": ref.get("raw", f"#{public_id}"),
            "start": ref.get("start", 0),
            "end": ref.get("end", 0),
            "task_id": target.public_id,
            "number": number,
            "title": target.title,
            "label": f"#{number}",
            "accessible": True,
        }

    def _project_user_ref(
        self, principal: Principal, ref: dict[str, Any]
    ) -> dict[str, Any]:
        user_id = ref.get("user_id")
        projected = dict(ref)
        if not isinstance(user_id, int):
            projected["email"] = None
            projected["nickname"] = None
            return projected
        if not self._collaborators.is_collaborator(principal.user_id, user_id):
            projected["email"] = None
            projected["nickname"] = None
        else:
            nicks = self._collaborators.nicknames_for_viewer(
                principal.user_id, {user_id}
            )
            projected["nickname"] = nicks.get(user_id)
        return projected

    @staticmethod
    def _private_task_ref(ref: dict[str, Any]) -> dict[str, Any]:
        return {
            "kind": "task",
            "raw": ref.get("raw", "#"),
            "start": ref.get("start", 0),
            "end": ref.get("end", 0),
            "accessible": False,
        }

    @staticmethod
    def _span_only_task_ref(ref: dict[str, Any]) -> dict[str, Any]:
        """Deleted / unknown target: keep chip span, no navigation payload."""
        return {
            "kind": "task",
            "raw": ref.get("raw", "#"),
            "start": ref.get("start", 0),
            "end": ref.get("end", 0),
        }

    def _resolve_user(
        self,
        people: list[User],
        nicknames: dict[int, str],
        token: RawCommentToken,
    ) -> dict[str, Any]:
        user = self._match_person(people, nicknames, token.value)
        if user is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Unknown or inaccessible mention {token.raw}",
            )
        return {
            "kind": "user",
            "raw": token.raw,
            "start": token.start,
            "end": token.end,
            "user_id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "nickname": nicknames.get(user.id),
            "label": user.display_name,
        }

    def _resolve_task(
        self, principal: Principal, token: RawCommentToken
    ) -> dict[str, Any]:
        target = self._lookup_task_ref(principal, token.value)
        if target is None or not self._access.may_access(
            principal, target, "tasks:read"
        ):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Unknown or inaccessible task ref {token.raw}",
            )
        number = self._viewer_number(principal.user_id, target)
        return {
            "kind": "task",
            "raw": token.raw,
            "start": token.start,
            "end": token.end,
            "task_id": target.public_id,
            "number": number,
            "title": target.title,
            "label": f"#{number}",
        }

    def _resolve_artifact(self, task: Task, token: RawCommentToken) -> dict[str, Any]:
        artifact_id = int(token.value)
        artifact = self._db.get(Artifact, artifact_id)
        if artifact is None or artifact.task_id != task.id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Unknown artifact ref {token.raw} on this task",
            )
        return {
            "kind": "artifact",
            "raw": token.raw,
            "start": token.start,
            "end": token.end,
            "artifact_id": artifact.id,
            "title": artifact.title,
            "label": artifact.title,
        }

    def _resolve_comment(self, task: Task, token: RawCommentToken) -> dict[str, Any]:
        comment_id = int(token.value)
        comment = self._db.get(TaskComment, comment_id)
        if comment is None or comment.task_id != task.id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Unknown comment ref {token.raw} on this task",
            )
        preview = comment.body.strip().splitlines()[0][:80] if comment.body else ""
        return {
            "kind": "comment",
            "raw": token.raw,
            "start": token.start,
            "end": token.end,
            "comment_id": comment.id,
            "label": preview or f"~{comment.id}",
        }

    def _lookup_task_ref(self, principal: Principal, value: str) -> Task | None:
        if value.isdigit():
            number = int(value)
            owned = self._db.scalar(
                select(Task).where(
                    Task.owner_user_id == principal.user_id,
                    Task.owner_task_number == number,
                )
            )
            if owned is not None:
                return owned
            return self._db.scalar(
                select(Task)
                .join(
                    Membership,
                    Membership.scope_task_id == Task.id,
                )
                .where(
                    Membership.user_id == principal.user_id,
                    Membership.scope_type == "task",
                    Membership.viewer_task_number == number,
                )
            )
        return self._db.scalar(select(Task).where(Task.public_id == value))

    def _viewer_number(self, viewer_user_id: int, task: Task) -> int:
        if task.owner_user_id == viewer_user_id:
            return task.owner_task_number
        shared = self._db.scalar(
            select(Membership.viewer_task_number).where(
                Membership.user_id == viewer_user_id,
                Membership.scope_type == "task",
                Membership.scope_task_id == task.id,
                Membership.viewer_task_number.is_not(None),
            )
        )
        return int(shared) if shared is not None else task.owner_task_number

    def _people_on_task(self, task: Task) -> list[User]:
        owner = self._db.get(User, task.owner_user_id)
        shared_ids = self._db.scalars(
            select(Membership.user_id).where(
                Membership.scope_type == "task",
                Membership.scope_task_id == task.id,
            )
        ).all()
        users = list(
            self._db.scalars(select(User).where(User.id.in_(shared_ids))).all()
        )
        if owner is not None:
            users = [owner, *[u for u in users if u.id != owner.id]]
        return users

    def _match_person(
        self,
        people: list[User],
        nicknames: dict[int, str],
        value: str,
    ) -> User | None:
        lowered = value.lower()
        nick_hits = [
            user
            for user in people
            if nicknames.get(user.id, "").lower() == lowered
        ]
        if len(nick_hits) == 1:
            return nick_hits[0]
        email_hits = [
            u for u in people if u.email is not None and u.email.lower() == lowered
        ]
        if email_hits:
            return email_hits[0]
        name_hits = [u for u in people if u.display_name.lower() == lowered]
        if len(name_hits) == 1:
            return name_hits[0]
        handle_hits = [
            u
            for u in people
            if self._handle(u.display_name) == lowered
            or (u.email is not None and u.email.split("@", 1)[0].lower() == lowered)
        ]
        if len(handle_hits) == 1:
            return handle_hits[0]
        return None

    @staticmethod
    def _handle(display_name: str) -> str:
        cleaned = "".join(
            ch if ch.isalnum() or ch in "._-" else "" for ch in display_name
        )
        return cleaned.lower()
