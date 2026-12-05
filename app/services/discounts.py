from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.discount import DiscountCode

ZERO = Decimal("0.00")


class DiscountError(Exception):
    """The discount code cannot be used for this sale (HTTP 400)."""


async def get_discount_by_code(db: AsyncSession, code: str) -> DiscountCode | None:
    result = await db.execute(
        select(DiscountCode).where(DiscountCode.code == code.strip().upper())
    )
    return result.scalar_one_or_none()


def price_with_discount(
    discount: DiscountCode, price: Decimal
) -> tuple[Decimal, Decimal]:
    """Return ``(final_price, discount_amount)`` for the given plan price."""
    if discount.percent_off is not None:
        amount = price * Decimal(discount.percent_off) / Decimal(100)
    else:
        amount = discount.amount_off or ZERO
    amount = min(amount, price).quantize(Decimal("0.01"))
    return (price - amount).quantize(Decimal("0.01")), amount


async def validate_discount(
    db: AsyncSession,
    code: str,
    *,
    plan_id: int,
    on_date: date,
) -> DiscountCode:
    discount = await get_discount_by_code(db, code)
    if discount is None or not discount.is_active:
        raise DiscountError("Invalid or inactive discount code")
    if discount.valid_from is not None and on_date < discount.valid_from:
        raise DiscountError("This discount code is not valid yet")
    if discount.valid_until is not None and on_date > discount.valid_until:
        raise DiscountError("This discount code has expired")
    if discount.max_uses is not None and discount.times_used >= discount.max_uses:
        raise DiscountError("This discount code has reached its usage limit")
    if discount.plan_id is not None and discount.plan_id != plan_id:
        raise DiscountError("This discount code does not apply to the selected plan")
    return discount
