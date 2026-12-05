"""Management reports and CSV exports."""

from collections.abc import AsyncIterator, Callable
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.core.deps import DbSession, require_roles
from app.core.utils import utc_today
from app.models.enums import Role
from app.models.user import User
from app.schemas.report import (
    AttendanceClassReport,
    AttendanceMemberReport,
    GroupBy,
    MembershipReport,
    RevenueReport,
    TrainerAttendanceReport,
    TrainerUtilisationReport,
)
from app.services import reports as report_service

router = APIRouter(prefix="/reports", tags=["reports"])

Finance = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]

FINANCE_EXPORTS = {"revenue", "payments"}

CSV_EXPORTS: dict[str, Callable[..., AsyncIterator[str]]] = {
    "revenue": report_service.revenue_csv_rows,
    "attendance-members": report_service.attendance_members_csv_rows,
    "attendance-classes": report_service.attendance_classes_csv_rows,
    "attendance-trainers": report_service.attendance_trainers_csv_rows,
    "payments": report_service.payments_csv_rows,
    "members": report_service.members_csv_rows,
}


def _window(
    date_from: date | None, date_to: date | None, *, default_days: int = 30
) -> tuple[date, date]:
    to_date = date_to or utc_today()
    from_date = date_from or (to_date - timedelta(days=default_days - 1))
    if from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from must be on or before date_to",
        )
    return from_date, to_date


@router.get("/revenue", response_model=RevenueReport, summary="Revenue by period and method")
async def revenue(
    db: DbSession,
    _: Finance,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    group_by: Annotated[GroupBy, Query()] = "day",
) -> RevenueReport:
    from_date, to_date = _window(date_from, date_to)
    return await report_service.revenue_report(
        db, date_from=from_date, date_to=to_date, group_by=group_by
    )


@router.get(
    "/attendance/members",
    response_model=AttendanceMemberReport,
    summary="Class attendance per member",
)
async def attendance_members(
    db: DbSession,
    _: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> AttendanceMemberReport:
    from_date, to_date = _window(date_from, date_to)
    return await report_service.attendance_by_member(
        db, date_from=from_date, date_to=to_date
    )


@router.get(
    "/attendance/classes",
    response_model=AttendanceClassReport,
    summary="Attendance and fill rate per class",
)
async def attendance_classes(
    db: DbSession,
    _: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> AttendanceClassReport:
    from_date, to_date = _window(date_from, date_to)
    return await report_service.attendance_by_class(
        db, date_from=from_date, date_to=to_date
    )


@router.get(
    "/attendance/trainers",
    response_model=TrainerAttendanceReport,
    summary="Attendance per trainer",
)
async def attendance_trainers(
    db: DbSession,
    _: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> TrainerAttendanceReport:
    from_date, to_date = _window(date_from, date_to)
    return await report_service.attendance_by_trainer(
        db, date_from=from_date, date_to=to_date
    )


@router.get(
    "/trainers/utilisation",
    response_model=TrainerUtilisationReport,
    summary="Booked seats versus capacity per trainer over time",
)
async def trainer_utilisation(
    db: DbSession,
    _: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    group_by: Annotated[GroupBy, Query()] = "week",
) -> TrainerUtilisationReport:
    from_date, to_date = _window(date_from, date_to)
    return await report_service.trainer_utilisation_report(
        db, date_from=from_date, date_to=to_date, group_by=group_by
    )


@router.get(
    "/memberships",
    response_model=MembershipReport,
    summary="Expiring and churned memberships",
)
async def memberships(
    db: DbSession,
    _: Staff,
    expiring_days: int = Query(default=30, ge=1, le=365),
    churn_days: int = Query(default=30, ge=1, le=365),
) -> MembershipReport:
    return await report_service.membership_report(
        db, expiring_days=expiring_days, churn_days=churn_days
    )


@router.get("/exports/{report_name}.csv", summary="Stream a report as CSV")
async def export_csv(
    report_name: str,
    db: DbSession,
    current: Staff,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    group_by: Annotated[GroupBy, Query()] = "day",
):
    if report_name not in CSV_EXPORTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown export. Available: {', '.join(sorted(CSV_EXPORTS))}",
        )
    if report_name in FINANCE_EXPORTS and current.role is Role.TRAINER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action",
        )

    from_date, to_date = _window(date_from, date_to)
    generator: AsyncIterator[str] = CSV_EXPORTS[report_name](
        db, date_from=from_date, date_to=to_date, group_by=group_by
    )
    return StreamingResponse(
        generator,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{report_name}-{to_date.isoformat()}.csv"'
            )
        },
    )
