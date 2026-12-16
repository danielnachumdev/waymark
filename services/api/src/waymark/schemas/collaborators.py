import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Display alias: Unicode letters/digits, . _ -, words separated by single spaces.
_NICKNAME_RE = re.compile(r"^[\w.-]+(?: [\w.-]+)*$", re.UNICODE)
_MULTI_SPACE_RE = re.compile(r"\s+")


class CollaboratorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str | None
    display_name: str
    nickname: str | None = None


class CollaboratorNicknamePatch(BaseModel):
    """Set or clear the caller's private nickname for an accepted collaborator."""

    nickname: str | None = Field(default=...)

    @field_validator("nickname", mode="before")
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        nickname = _MULTI_SPACE_RE.sub(" ", value.strip().lstrip("@"))
        if len(nickname) < 1 or len(nickname) > 32:
            raise ValueError("Nickname must be 1–32 characters")
        if not _NICKNAME_RE.fullmatch(nickname):
            raise ValueError(
                "Nickname may use letters (any language), digits, spaces, and . _ -"
            )
        return nickname


class CollaboratorRequestCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class CollaboratorRequestOut(BaseModel):
    id: int
    direction: str  # incoming | outgoing
    status: str
    user_id: int
    email: str | None
    display_name: str
    created_at: datetime
    responded_at: datetime | None
