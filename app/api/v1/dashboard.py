from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import DbSession, require_roles
from app.core.utils import club_today
from app.models.enums import Role
from app.models.user import User
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard import build_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


@router.get("/summary", response_model=DashboardSummary)
async def summary(
    db: DbSession,
    _: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> DashboardSummary:
    """Key numbers for the front-desk dashboard, optionally over a date range."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from must be on or before date_to",
        )
    if date_to is None and date_from is not None and date_from > club_today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from cannot be in the future",
        )
    return await build_summary(db, date_from=date_from, date_to=date_to)
