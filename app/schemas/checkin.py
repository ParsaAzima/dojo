from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.member import MemberRead


class CheckInCreate(BaseModel):
    member_id: int = Field(gt=0)


class CheckInRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    member_id: int
    membership_id: int | None
    checked_in_at: datetime
    checked_out_at: datetime | None
    checked_in_by_id: int | None
    created_at: datetime
    member: MemberRead
