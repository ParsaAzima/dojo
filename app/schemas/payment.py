from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PaymentMethod, PaymentStatus
from app.schemas.member import MemberRead


class PaymentCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"member_id": 1, "amount": "50.00", "method": "cash"}]}
    )

    member_id: int = Field(gt=0)
    membership_id: int | None = Field(default=None, gt=0)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    method: PaymentMethod
    status: PaymentStatus = PaymentStatus.PAID
    paid_at: datetime | None = None
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("paid_at")
    @classmethod
    def normalize_paid_at(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            return value.astimezone(UTC).replace(tzinfo=None)
        return value


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    member_id: int
    membership_id: int | None
    amount: Decimal
    method: PaymentMethod
    status: PaymentStatus
    paid_at: datetime | None
    reference: str | None
    note: str | None
    recorded_by_id: int | None
    created_at: datetime
    member: MemberRead
