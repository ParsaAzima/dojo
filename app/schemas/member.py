from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field

from app.models.enums import MemberStatus


class MemberBase(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=3, max_length=30)
    email: EmailStr | None = None
    birth_date: date | None = None
    branch_id: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class MemberCreate(MemberBase):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "first_name": "Sara",
                    "last_name": "Ahmadi",
                    "phone": "09121234567",
                    "email": "sara@example.com",
                }
            ]
        }
    )

    joined_at: date | None = None


class MemberUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    phone: str | None = Field(default=None, min_length=3, max_length=30)
    email: EmailStr | None = None
    birth_date: date | None = None
    branch_id: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=2000)
    status: MemberStatus | None = None


class MemberRead(MemberBase):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "first_name": "Sara",
                    "last_name": "Ahmadi",
                    "phone": "09121234567",
                    "email": "sara@example.com",
                    "status": "active",
                    "joined_at": "2026-01-15",
                    "created_at": "2026-01-15T09:00:00",
                    "full_name": "Sara Ahmadi",
                }
            ]
        },
    )

    id: int
    status: MemberStatus
    joined_at: date
    photo_url: str | None = None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()
