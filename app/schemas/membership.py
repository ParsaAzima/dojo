from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MembershipStatus
from app.schemas.discount import DiscountCodeRead
from app.schemas.member import MemberRead
from app.schemas.plan import PlanRead


class MembershipCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "member_id": 1,
                    "plan_id": 1,
                    "discount_code": "SUMMER20",
                }
            ]
        }
    )

    member_id: int = Field(gt=0)
    plan_id: int = Field(gt=0)
    start_date: date | None = None
    price_paid: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    discount_code: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


class MembershipFreezeCreate(BaseModel):
    days: int = Field(ge=1, le=180, description="Calendar days to pause the membership")
    reason: str | None = Field(default=None, max_length=500)
    start_date: date | None = Field(
        default=None, description="Defaults to today; cannot be in the past"
    )


class MembershipFreezeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    membership_id: int
    start_date: date
    end_date: date
    days: int
    reason: str | None
    cancelled_on: date | None
    used_days: int
    created_at: datetime


class MembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    member_id: int
    plan_id: int
    start_date: date
    end_date: date
    status: MembershipStatus
    price_paid: Decimal
    discount_code_id: int | None
    discount_amount: Decimal
    sessions_used: int
    notes: str | None
    created_at: datetime
    member: MemberRead
    plan: PlanRead
    discount_code: DiscountCodeRead | None = None
    freezes: list[MembershipFreezeRead] = []
