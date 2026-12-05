from pydantic import BaseModel


class Page[T](BaseModel):
    """Standard paginated response envelope."""

    items: list[T]
    total: int
    skip: int
    limit: int


class Message(BaseModel):
    detail: str
