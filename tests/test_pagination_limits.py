from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import settings
from app.models.member import Member
from app.services.pagination import paginate


async def test_list_endpoints_reject_oversized_limits(
    client: AsyncClient, admin_headers
) -> None:
    for path in (
        "/api/v1/members",
        "/api/v1/payments",
        "/api/v1/classes",
        "/api/v1/notifications",
        "/api/v1/audit-logs",
    ):
        response = await client.get(f"{path}?limit=5000", headers=admin_headers)
        assert response.status_code == 422, path


async def test_paginate_clamps_the_limit_as_a_last_resort(
    session_factory, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "max_page_size", 2)

    async with session_factory() as session:
        for index in range(5):
            session.add(
                Member(
                    first_name=f"Member {index}",
                    last_name="Paging",
                    phone=f"0912900000{index}",
                )
            )
        await session.commit()

        total, items = await paginate(
            session,
            select(Member).order_by(Member.id),
            select(func.count()).select_from(Member),
            skip=0,
            limit=1000,
        )

    assert total == 5
    assert len(items) == 2
