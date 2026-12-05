from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DiscountCodeCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"code": "SUMMER20", "percent_off": 20, "max_uses": 100}]}
    )

    code: str = Field(min_length=3, max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    percent_off: int | None = Field(default=None, ge=1, le=100)
    amount_off: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    plan_id: int | None = Field(default=None, gt=0)
    valid_from: date | None = None
    valid_until: date | None = None
    max_uses: int | None = Field(default=None, gt=0)
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def check_rules(self) -> "DiscountCodeCreate":
        if (self.percent_off is None) == (self.amount_off is None):
            raise ValueError("Set exactly one of percent_off or amount_off")
        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_until < self.valid_from
        ):
            raise ValueError("valid_until must be on or after valid_from")
        return self


class DiscountCodeUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    valid_until: date | None = None
    max_uses: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class DiscountCodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    description: str | None
    percent_off: int | None
    amount_off: Decimal | None
    plan_id: int | None
    valid_from: date | None
    valid_until: date | None
    max_uses: int | None
    times_used: int
    is_active: bool
    created_at: datetime
