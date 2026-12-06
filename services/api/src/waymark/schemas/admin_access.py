from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdminPermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    description: str


class AdminRoleOut(BaseModel):
    id: int
    name: str
    description: str
    is_system: bool
    permission_codes: list[str]
    global_assignment_count: int
    task_assignment_count: int
    token_count: int


class AdminRoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=255)
    permission_codes: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()


class AdminRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, max_length=255)
    permission_codes: list[str] | None = None

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class AdminUserRoleOut(BaseModel):
    membership_id: int
    role_id: int
    role_name: str


class AdminUserOut(BaseModel):
    id: int
    email: str | None
    display_name: str
    created_at: datetime
    global_roles: list[AdminUserRoleOut]


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=12, max_length=200)
    role_id: int | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be blank")
        return cleaned


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, min_length=3, max_length=320)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be blank")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip().lower()


class AdminAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    role_id: int


class AdminAssignmentOut(BaseModel):
    id: int
    user_id: int
    user_email: str | None
    user_display_name: str
    role_id: int
    role_name: str
    scope_type: str
    scope_task_id: str | None = None
    task_number: int | None = None
    task_title: str | None = None
    created_at: datetime
