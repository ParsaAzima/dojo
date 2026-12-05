"""Self-service endpoints available to member accounts."""

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select

from app.core.config import settings
from app.core.deps import DbSession, MemberUser
from app.models.checkin import CheckIn
from app.models.enums import BookingStatus, WaitlistStatus
from app.models.family import Family
from app.models.gym_class import Booking, ClassSession, WaitlistEntry
from app.models.member import Member
from app.models.membership import Membership
from app.models.notification import Notification
from app.models.payment import Payment
from app.schemas.booking import BookingRead, MemberBookingCreate
from app.schemas.checkin import CheckInRead
from app.schemas.common import Page
from app.schemas.family import FamilyRead
from app.schemas.member import MemberRead
from app.schemas.membership import MembershipRead
from app.schemas.notification import MemberNotificationRead
from app.schemas.payment import PaymentRead
from app.schemas.waitlist import WaitlistRead
from app.services.bookings import (
    BookingConflict,
    BookingNotAllowed,
    book_into_session,
    get_booking,
    set_booking_status,
)
from app.services.memberships import (
    expire_stale_memberships,
    get_active_membership,
    get_current_membership,
)
from app.services.pagination import paginate
from app.services.pdf import payment_receipt_pdf
from app.services.waitlist import cancel_waitlist_entry, join_waitlist

router = APIRouter(prefix="/me", tags=["me"])


@router.get("/profile", response_model=MemberRead, summary="My member profile")
async def my_profile(db: DbSession, user: MemberUser) -> Member:
    member = await db.get(Member, user.member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member profile not found"
        )
    return member


@router.get("/family", response_model=FamilyRead, summary="My family billing account")
async def my_family(db: DbSession, user: MemberUser) -> Family:
    member = await db.get(Member, user.member_id)
    if member is None or member.family_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No family account"
        )
    family = await db.get(Family, member.family_id)
    if family is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No family account"
        )
    return family


@router.get("/membership", response_model=MembershipRead, summary="My current membership")
async def my_membership(db: DbSession, user: MemberUser) -> Membership:
    await expire_stale_memberships(db)
    membership = await get_current_membership(db, user.member_id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No active membership"
        )
    return membership


@router.get("/checkins", response_model=Page[CheckInRead], summary="My visit history")
async def my_checkins(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[CheckInRead]:
    query = select(CheckIn).where(CheckIn.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(CheckIn)
        .where(CheckIn.member_id == user.member_id)
    )
    total, items = await paginate(
        db,
        query.order_by(CheckIn.checked_in_at.desc(), CheckIn.id.desc()),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/payments", response_model=Page[PaymentRead], summary="My payments")
async def my_payments(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PaymentRead]:
    query = select(Payment).where(Payment.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(Payment)
        .where(Payment.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(Payment.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get(
    "/notifications",
    response_model=Page[MemberNotificationRead],
    summary="My notifications",
)
async def my_notifications(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[MemberNotificationRead]:
    query = select(Notification).where(Notification.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(Notification)
        .where(Notification.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(Notification.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get(
    "/payments/{payment_id}/receipt",
    response_class=PlainTextResponse,
    summary="Download a payment receipt",
)
async def payment_receipt(
    payment_id: int, db: DbSession, user: MemberUser
) -> PlainTextResponse:
    payment = await db.get(Payment, payment_id)
    if payment is None or payment.member_id != user.member_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )

    member = await db.get(Member, user.member_id)
    name = f"{member.first_name} {member.last_name}".strip() if member else "Member"
    lines = [
        f"{settings.club_name} - Payment receipt",
        "-" * 40,
        f"Receipt:   #{payment.id}",
        f"Member:    {name}",
        f"Amount:    {payment.amount}",
        f"Method:    {payment.method.value}",
        f"Status:    {payment.status.value}",
        f"Created:   {payment.created_at.isoformat(timespec='minutes')}",
        f"Paid at:   {payment.paid_at.isoformat(timespec='minutes') if payment.paid_at else '-'}",
        "-" * 40,
        "Thank you for training with us!",
    ]
    return PlainTextResponse(
        "\n".join(lines) + "\n",
        headers={
            "Content-Disposition": f'attachment; filename="receipt-{payment.id}.txt"'
        },
    )


@router.get(
    "/payments/{payment_id}/receipt.pdf",
    response_class=Response,
    summary="Download my payment receipt as PDF",
)
async def my_payment_receipt_pdf(
    payment_id: int, db: DbSession, user: MemberUser
) -> Response:
    payment = await db.get(Payment, payment_id)
    if payment is None or payment.member_id != user.member_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )

    member = await db.get(Member, user.member_id)
    content = payment_receipt_pdf(
        club_name=settings.club_name, payment=payment, member=member
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="receipt-{payment.id}.pdf"'
        },
    )


@router.get("/bookings", response_model=Page[BookingRead], summary="My class bookings")
async def my_bookings(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[BookingRead]:
    query = select(Booking).where(Booking.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(Booking)
        .where(Booking.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(Booking.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/bookings",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Book a class for myself",
)
async def book_class(
    payload: MemberBookingCreate, db: DbSession, user: MemberUser
) -> Booking:
    await expire_stale_memberships(db)
    if await get_active_membership(db, user.member_id) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active membership is required to book classes",
        )

    session = await db.get(ClassSession, payload.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Class not found"
        )

    member = await db.get(Member, user.member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member profile not found"
        )

    try:
        return await book_into_session(db, session, member)
    except BookingNotAllowed as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except BookingConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingRead,
    summary="Cancel one of my bookings",
)
async def cancel_my_booking(
    booking_id: int, db: DbSession, user: MemberUser
) -> Booking:
    booking = await get_booking(db, booking_id)
    if booking is None or booking.member_id != user.member_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found"
        )
    if booking.status is not BookingStatus.BOOKED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only active bookings can be cancelled (current: {booking.status})",
        )
    return await set_booking_status(db, booking, BookingStatus.CANCELLED)


@router.get("/waitlist", response_model=Page[WaitlistRead], summary="My waitlist entries")
async def my_waitlist(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[WaitlistRead]:
    query = select(WaitlistEntry).where(WaitlistEntry.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(WaitlistEntry)
        .where(WaitlistEntry.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(WaitlistEntry.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/waitlist",
    response_model=WaitlistRead,
    status_code=status.HTTP_201_CREATED,
    summary="Join the waitlist of a full class",
)
async def join_class_waitlist(
    payload: MemberBookingCreate, db: DbSession, user: MemberUser
) -> WaitlistEntry:
    await expire_stale_memberships(db)
    if await get_active_membership(db, user.member_id) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active membership is required to join a waitlist",
        )

    session = await db.get(ClassSession, payload.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Class not found"
        )
    member = await db.get(Member, user.member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member profile not found"
        )

    try:
        return await join_waitlist(db, session, member)
    except BookingNotAllowed as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except BookingConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.delete(
    "/waitlist/{entry_id}",
    response_model=WaitlistRead,
    summary="Leave a class waitlist",
)
async def leave_class_waitlist(
    entry_id: int, db: DbSession, user: MemberUser
) -> WaitlistEntry:
    entry = await db.get(WaitlistEntry, entry_id)
    if entry is None or entry.member_id != user.member_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Waitlist entry not found"
        )
    if entry.status is not WaitlistStatus.WAITING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only waiting entries can be cancelled (current: {entry.status})",
        )
    return await cancel_waitlist_entry(db, entry)
