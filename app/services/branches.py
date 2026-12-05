from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User


class BranchError(Exception):
    """The requested branch cannot be used (HTTP 400)."""


def scoped_branch_id(user: User) -> int | None:
    """The branch a staff account is limited to; ``None`` means all branches."""
    if user.role is Role.ADMIN:
        return None
    return user.branch_id


async def resolve_branch_id(
    db: AsyncSession, user: User, requested: int | None
) -> int | None:
    """Validate and apply the branch a staff account may write to."""
    scoped = scoped_branch_id(user)
    if scoped is not None:
        if requested is not None and requested != scoped:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only manage records for your own branch",
            )
        return scoped

    if requested is None:
        return None
    branch = await db.get(Branch, requested)
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found"
        )
    if not branch.is_active:
        raise BranchError("Branch is no longer active")
    return branch.id


def can_access_branch(user: User, branch_id: int | None) -> bool:
    scoped = scoped_branch_id(user)
    return scoped is None or branch_id == scoped
