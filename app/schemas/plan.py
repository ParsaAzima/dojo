from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PlanBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    duration_days: int = Field(gt=0, le=3650)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    sessions_limit: int | None = Field(default=None, gt=0)


class PlanCreate(PlanBase):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Monthly unlimited",
                    "duration_days": 30,
                    "price": "50.00",
                }
            ]
        }
    )


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    duration_days: int | None = Field(default=None, gt=0, le=3650)
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    sessions_limit: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class PlanRead(PlanBase):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "Monthly unlimited",
                    "duration_days": 30,
                    "price": "50.00",
                    "sessions_limit": None,
                    "is_active": True,
                    "created_at": "2026-01-01T08:00:00",
                }
            ]
        },
    )

    id: int
    is_active: bool
    created_at: datetime
