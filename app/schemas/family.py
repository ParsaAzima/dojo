from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.member import MemberRead


class FamilyBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    billing_email: EmailStr | None = None
    billing_phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=2000)


class FamilyCreate(FamilyBase):
    pass


class FamilyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    billing_email: EmailStr | None = None
    billing_phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class FamilyMemberChange(BaseModel):
    member_id: int = Field(gt=0)


class FamilyRead(FamilyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime
    members: list[MemberRead] = []


class FamilySummary(BaseModel):
    id: int
    name: str
    member_count: int
    active_member_count: int
    active_membership_count: int
    total_paid: Decimal
