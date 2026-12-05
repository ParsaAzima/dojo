from sqlalchemy.ext.asyncio import AsyncSession

from app.models.member import Member
from app.schemas.member import MemberCreate, MemberUpdate


async def create_member(db: AsyncSession, payload: MemberCreate) -> Member:
    data = payload.model_dump()
    data["phone"] = data["phone"].strip()
    if data.get("email"):
        data["email"] = data["email"].lower()
    if data.get("joined_at") is None:
        data.pop("joined_at")
    member = Member(**data)
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member


async def update_member(db: AsyncSession, member: Member, payload: MemberUpdate) -> Member:
    updates = payload.model_dump(exclude_unset=True)
    if "phone" in updates and updates["phone"] is not None:
        updates["phone"] = updates["phone"].strip()
    if updates.get("email"):
        updates["email"] = updates["email"].lower()
    for field, value in updates.items():
        setattr(member, field, value)
    await db.commit()
    await db.refresh(member)
    return member
