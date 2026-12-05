from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class InviteRead(BaseModel):
    token: str
    expires_at: datetime


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=20, max_length=128)
    password: str = Field(min_length=8, max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetAccepted(BaseModel):
    detail: str
    reset_token: str | None = None
    expires_at: datetime | None = None


class PasswordResetComplete(BaseModel):
    token: str = Field(min_length=20, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
