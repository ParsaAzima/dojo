from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.schemas.branch import BranchCreate, BranchRead, BranchUpdate
from app.schemas.common import Page
from app.services.pagination import paginate

router = APIRouter(prefix="/branches", tags=["branches"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_branch_or_404(db: AsyncSession, branch_id: int) -> Branch:
    branch = await db.get(Branch, branch_id)
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found"
        )
    return branch


async def _ensure_name_available(
    db: AsyncSession, name: str, *, exclude_id: int | None = None
) -> None:
    query = select(Branch.id).where(func.lower(Branch.name) == name.strip().lower())
    if exclude_id is not None:
        query = query.where(Branch.id != exclude_id)
    if (await db.execute(query)).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A branch with this name already exists",
        )


@router.post("", response_model=BranchRead, status_code=status.HTTP_201_CREATED)
async def create_branch(payload: BranchCreate, db: DbSession, _: AdminUser) -> Branch:
    await _ensure_name_available(db, payload.name)
    branch = Branch(**payload.model_dump())
    db.add(branch)
    await db.commit()
    await db.refresh(branch)
    return branch


@router.get("", response_model=Page[BranchRead])
async def list_branches(
    db: DbSession,
    _: Staff,
    active_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[BranchRead]:
    query = select(Branch)
    count_query = select(func.count()).select_from(Branch)
    if active_only:
        query = query.where(Branch.is_active.is_(True))
        count_query = count_query.where(Branch.is_active.is_(True))

    total, items = await paginate(
        db, query.order_by(Branch.name), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{branch_id}", response_model=BranchRead)
async def get_branch(branch_id: int, db: DbSession, _: Staff) -> Branch:
    return await _get_branch_or_404(db, branch_id)


@router.patch("/{branch_id}", response_model=BranchRead)
async def update_branch(
    branch_id: int, payload: BranchUpdate, db: DbSession, _: AdminUser
) -> Branch:
    branch = await _get_branch_or_404(db, branch_id)
    if payload.name is not None:
        await _ensure_name_available(db, payload.name, exclude_id=branch.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(branch, field, value)
    await db.commit()
    await db.refresh(branch)
    return branch
