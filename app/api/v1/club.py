from fastapi import APIRouter

from app.core.config import settings
from app.core.deps import ActiveUser
from app.schemas.club import ClubSettings

router = APIRouter(prefix="/club", tags=["club"])


@router.get("", response_model=ClubSettings, summary="Club name and display settings")
async def read_club_settings(_: ActiveUser) -> ClubSettings:
    """Name, timezone, currency and formatting locale for this club."""
    return ClubSettings(
        name=settings.club_name,
        timezone=settings.club_timezone,
        currency=settings.club_currency,
        locale=settings.club_locale,
    )
