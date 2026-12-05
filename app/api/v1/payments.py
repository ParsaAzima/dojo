from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import DbSession, require_roles
from app.models.enums import PaymentMethod, PaymentStatus, Role
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.user import User
from app.schemas.common import Page
from app.schemas.payment import PaymentCreate, PaymentRead
from app.services.audit import record as audit_record
from app.services.pagination import paginate
from app.services.payments import create_payment, mark_paid, refund_payment
from app.services.pdf import payment_receipt_pdf

router = APIRouter(prefix="/payments", tags=["payments"])

Finance = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]


async def _get_payment_or_404(db: AsyncSession, payment_id: int) -> Payment:
    payment = await db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    return payment


@router.post("", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
async def record_payment(payload: PaymentCreate, db: DbSession, current: Finance) -> Payment:
    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    if payload.membership_id is not None:
        membership = await db.get(Membership, payload.membership_id)
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found"
            )
        if membership.member_id != member.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Membership does not belong to this member",
            )

    return await create_payment(db, payload, recorded_by_id=current.id)


@router.get("", response_model=Page[PaymentRead])
async def list_payments(
    db: DbSession,
    _: Finance,
    member_id: int | None = Query(default=None, gt=0),
    payment_status: Annotated[PaymentStatus | None, Query(alias="status")] = None,
    method: Annotated[PaymentMethod | None, Query()] = None,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PaymentRead]:
    query = select(Payment)
    count_query = select(func.count()).select_from(Payment)
    filters = []
    if member_id is not None:
        filters.append(Payment.member_id == member_id)
    if payment_status is not None:
        filters.append(Payment.status == payment_status)
    if method is not None:
        filters.append(Payment.method == method)
    if from_date is not None:
        filters.append(Payment.created_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        filters.append(
            Payment.created_at < datetime.combine(to_date + timedelta(days=1), time.min)
        )
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(Payment.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{payment_id}", response_model=PaymentRead)
async def get_payment(payment_id: int, db: DbSession, _: Finance) -> Payment:
    return await _get_payment_or_404(db, payment_id)


@router.get("/{payment_id}/receipt.pdf", summary="Download a payment receipt as PDF")
async def receipt_pdf(payment_id: int, db: DbSession, _: Finance) -> Response:
    payment = await _get_payment_or_404(db, payment_id)
    content = payment_receipt_pdf(
        club_name=settings.club_name, payment=payment, member=payment.member
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="receipt-{payment.id}.pdf"'
        },
    )


@router.post("/{payment_id}/pay", response_model=PaymentRead)
async def complete_payment(payment_id: int, db: DbSession, _: Finance) -> Payment:
    payment = await _get_payment_or_404(db, payment_id)
    if payment.status is not PaymentStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only pending payments can be completed (current: {payment.status})",
        )
    return await mark_paid(db, payment)


@router.post("/{payment_id}/refund", response_model=PaymentRead)
async def refund(
    payment_id: int, request: Request, db: DbSession, current: AdminUser
) -> Payment:
    payment = await _get_payment_or_404(db, payment_id)
    if payment.status is not PaymentStatus.PAID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only paid payments can be refunded (current: {payment.status})",
        )
    refunded = await refund_payment(db, payment)
    await audit_record(
        db,
        actor_id=current.id,
        action="payment.refund",
        entity_type="payment",
        entity_id=refunded.id,
        detail=f"Amount {refunded.amount}",
        request=request,
    )
    return refunded
