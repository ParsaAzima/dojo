from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utcnow
from app.models.enums import PaymentStatus
from app.models.payment import Payment
from app.schemas.payment import PaymentCreate


async def reload_payment(db: AsyncSession, payment_id: int) -> Payment:
    result = await db.execute(
        select(Payment)
        .where(Payment.id == payment_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def create_payment(
    db: AsyncSession, payload: PaymentCreate, *, recorded_by_id: int | None
) -> Payment:
    payment = Payment(**payload.model_dump(), recorded_by_id=recorded_by_id)
    if payment.status is PaymentStatus.PAID and payment.paid_at is None:
        payment.paid_at = utcnow()
    db.add(payment)
    await db.commit()
    return await reload_payment(db, payment.id)


async def mark_paid(db: AsyncSession, payment: Payment) -> Payment:
    payment.status = PaymentStatus.PAID
    payment.paid_at = utcnow()
    await db.commit()
    return await reload_payment(db, payment.id)


async def refund_payment(db: AsyncSession, payment: Payment) -> Payment:
    payment.status = PaymentStatus.REFUNDED
    await db.commit()
    return await reload_payment(db, payment.id)
