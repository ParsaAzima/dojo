from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import BookingStatus
from app.schemas.member import MemberRead


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


class ClassSessionBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    trainer_id: int | None = Field(default=None, gt=0)
    branch_id: int | None = Field(default=None, gt=0)
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(gt=0, le=500)
    room: str | None = Field(default=None, max_length=80)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_datetime(cls, value: datetime) -> datetime:
        return _to_naive_utc(value)

    @model_validator(mode="after")
    def check_window(self) -> "ClassSessionBase":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class ClassSessionCreate(ClassSessionBase):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "BJJ Fundamentals",
                    "starts_at": "2026-06-01T18:00:00",
                    "ends_at": "2026-06-01T19:00:00",
                    "capacity": 12,
                    "room": "Mat A",
                }
            ]
        }
    )


class ClassSessionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    trainer_id: int | None = Field(default=None, gt=0)
    branch_id: int | None = Field(default=None, gt=0)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    capacity: int | None = Field(default=None, gt=0, le=500)
    room: str | None = Field(default=None, max_length=80)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_datetime(cls, value: datetime | None) -> datetime | None:
        return _to_naive_utc(value) if value is not None else None


class ClassSessionRead(ClassSessionBase):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "BJJ Fundamentals",
                    "starts_at": "2026-06-01T18:00:00",
                    "ends_at": "2026-06-01T19:00:00",
                    "capacity": 12,
                    "room": "Mat A",
                    "is_cancelled": False,
                    "booked_count": 3,
                    "available_spots": 9,
                    "created_at": "2026-05-20T10:00:00",
                }
            ]
        },
    )

    id: int
    is_cancelled: bool
    booked_count: int = 0
    available_spots: int = 0
    created_at: datetime


class BookingCreate(BaseModel):
    member_id: int = Field(gt=0)


class MemberBookingCreate(BaseModel):
    session_id: int = Field(gt=0)


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    member_id: int
    status: BookingStatus
    booked_at: datetime
    created_at: datetime
    member: MemberRead
