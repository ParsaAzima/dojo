from datetime import UTC, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import PrivateSessionStatus
from app.schemas.member import MemberRead


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


class TrainerAvailabilityCreate(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday … 6 = Sunday")
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check_window(self) -> "TrainerAvailabilityCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class TrainerAvailabilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trainer_id: int
    weekday: int
    start_time: time
    end_time: time
    is_active: bool
    created_at: datetime


class PrivateSessionCreate(BaseModel):
    trainer_id: int = Field(gt=0)
    member_id: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    room: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=2000)
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_datetime(cls, value: datetime) -> datetime:
        return _to_naive_utc(value)

    @model_validator(mode="after")
    def check_window(self) -> "PrivateSessionCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class PrivateSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trainer_id: int | None
    member_id: int
    starts_at: datetime
    ends_at: datetime
    status: PrivateSessionStatus
    room: str | None
    notes: str | None
    price: Decimal | None
    created_at: datetime
    member: MemberRead
