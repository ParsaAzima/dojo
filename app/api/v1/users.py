from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.schemas.common import Page
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.audit import record as audit_record
from app.services.users import create_user, get_user_by_email, update_user

router = APIRouter(prefix="/users", tags=["users"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]


async def _ensure_branch(db: AsyncSession, branch_id: int | None) -> None:
    if branch_id is None:
        return
    branch = await db.get(Branch, branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    if not branch.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Branch is no longer active"
        )


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_staff_user(
    payload: UserCreate, request: Request, db: DbSession, current: AdminUser
) -> User:
    """Create a staff account (admin only)."""
    if payload.role is Role.MEMBER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Member accounts are created through the member invitation flow",
        )
    if await get_user_by_email(db, payload.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered"
        )
    await _ensure_branch(db, payload.branch_id)
    user = await create_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role=payload.role,
        branch_id=payload.branch_id,
    )
    await audit_record(
        db,
        actor_id=current.id,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        detail=f"role={user.role.value}",
        request=request,
    )
    return user


@router.get("", response_model=Page[UserRead])
async def list_users(
    db: DbSession,
    _: AdminUser,
    search: str | None = Query(default=None, description="Match email or full name"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[UserRead]:
    query = select(User)
    count_query = select(func.count()).select_from(User)
    if search:
        pattern = f"%{search.strip()}%"
        condition = or_(User.email.ilike(pattern), User.full_name.ilike(pattern))
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = (await db.execute(count_query)).scalar_one()
    rows = (await db.execute(query.order_by(User.id).offset(skip).limit(limit))).scalars().all()
    items = [UserRead.model_validate(row) for row in rows]
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{user_id}", response_model=UserRead)
async def get_user(user_id: int, db: DbSession, _: AdminUser) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.patch("/{user_id}", response_model=UserRead)
async def patch_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: DbSession,
    current: AdminUser,
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.member_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Member accounts are managed through the invitation flow",
        )
    if payload.role is Role.MEMBER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Staff accounts cannot be turned into member accounts",
        )
    if user.id == current.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account",
        )

    await _ensure_branch(db, payload.branch_id)

    before_role, before_active = user.role, user.is_active
    updated = await update_user(db, user, payload)

    if updated.role is not before_role:
        await audit_record(
            db,
            actor_id=current.id,
            action="user.role_changed",
            entity_type="user",
            entity_id=updated.id,
            detail=f"{before_role.value} -> {updated.role.value}",
            request=request,
        )
    if updated.is_active is not before_active:
        await audit_record(
            db,
            actor_id=current.id,
            action="user.status_changed",
            entity_type="user",
            entity_id=updated.id,
            detail="activated" if updated.is_active else "deactivated",
            request=request,
        )
    return updated
