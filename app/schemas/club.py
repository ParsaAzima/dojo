from pydantic import BaseModel


class ClubSettings(BaseModel):
    """Club identity and display settings consumed by the management UI."""

    name: str
    timezone: str
    currency: str
    locale: str
