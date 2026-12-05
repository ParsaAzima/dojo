import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.utils import club_today


def test_unknown_club_timezone_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(club_timezone="Mars/Olympus_Mons")


def test_club_today_uses_configured_timezone(monkeypatch) -> None:
    timezone = "Pacific/Kiritimati"
    monkeypatch.setattr(settings, "club_timezone", timezone)

    assert club_today() == datetime.now(ZoneInfo(timezone)).date()


async def test_member_joined_at_uses_club_timezone(
    client: AsyncClient, admin_headers, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "club_timezone", "Pacific/Kiritimati")
    suffix = uuid.uuid4().hex[:8]
    response = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Tz",
            "last_name": suffix,
            "phone": f"0912{suffix[:7]}",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["joined_at"] == club_today().isoformat()
