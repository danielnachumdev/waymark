from datetime import datetime

from pydantic import BaseModel, Field


class PasswordResetCreatedOut(BaseModel):
    id: int
    user_id: int
    expires_at: datetime
    created_at: datetime
    token: str
    reset_path: str


class PasswordResetPreviewOut(BaseModel):
    valid: bool
    email: str | None
    expires_at: datetime


class PasswordResetCompleteIn(BaseModel):
    token: str = Field(min_length=8, max_length=200)
    password: str = Field(min_length=12, max_length=200)
