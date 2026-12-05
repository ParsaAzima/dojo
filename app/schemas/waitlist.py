from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import WaitlistStatus
from app.schemas.member import MemberRead


class WaitlistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    member_id: int
    status: WaitlistStatus
    promoted_at: datetime | None
    created_at: datetime
    member: MemberRead
