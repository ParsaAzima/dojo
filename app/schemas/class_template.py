from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ClassTemplateBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    trainer_id: int | None = Field(default=None, gt=0)
    weekday: int = Field(ge=0, le=6, description="0 = Monday … 6 = Sunday")
    start_time: time
    duration_minutes: int = Field(default=60, ge=15, le=300)
    capacity: int = Field(gt=0, le=500)
    room: str | None = Field(default=None, max_length=80)
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def check_range(self) -> "ClassTemplateBase":
        if self.starts_on is not None and self.ends_on is not None:
            if self.ends_on < self.starts_on:
                raise ValueError("ends_on must be on or after starts_on")
        return self


class ClassTemplateCreate(ClassTemplateBase):
    pass


class ClassTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    trainer_id: int | None = Field(default=None, gt=0)
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=300)
    capacity: int | None = Field(default=None, gt=0, le=500)
    room: str | None = Field(default=None, max_length=80)
    ends_on: date | None = None
    is_active: bool | None = None


class ClassTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    trainer_id: int | None
    weekday: int
    start_time: time
    duration_minutes: int
    capacity: int
    room: str | None
    starts_on: date
    ends_on: date | None
    is_active: bool
    last_generated_on: date | None
    created_at: datetime


class ClassTemplateGenerateRead(BaseModel):
    created: int
    session_ids: list[int]
