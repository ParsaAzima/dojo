from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import DbSession, require_roles
from app.models.enums import Role
from app.models.user import User
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard import build_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


@router.get("/summary", response_model=DashboardSummary)
async def summary(db: DbSession, _: Staff) -> DashboardSummary:
    """Key numbers for the front-desk dashboard."""
    return await build_summary(db)
