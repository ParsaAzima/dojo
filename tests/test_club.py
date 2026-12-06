import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings


async def test_club_settings_require_authentication(client: AsyncClient) -> None:
    response = await client.get("/api/v1/club")

    assert response.status_code == 401


async def test_club_settings_return_configured_values(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.get("/api/v1/club", headers=admin_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"name", "timezone", "currency", "locale"}
    assert body["name"]
    assert body["currency"].isupper()
    assert body["locale"] in {"en", "fa"}


def test_currency_is_normalised_to_iso_code() -> None:
    settings = Settings(club_currency="irr")

    assert settings.club_currency == "IRR"


def test_invalid_currency_is_rejected() -> None:
    with pytest.raises(ValidationError, match="club_currency"):
        Settings(club_currency="dollars")


def test_invalid_locale_is_rejected() -> None:
    with pytest.raises(ValidationError, match="club_locale"):
        Settings(club_locale="de")
