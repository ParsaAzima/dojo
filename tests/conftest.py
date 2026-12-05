import uuid
from collections.abc import AsyncIterator, Callable

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.core.ratelimit import reset_rate_limits
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.enums import Role
from app.models.user import User


@pytest.fixture(autouse=True)
def _isolated_rate_limits() -> None:
    reset_rate_limits()


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(connection, _record) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield engine
    await engine.dispose()


@pytest.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def client(session_factory) -> AsyncIterator[AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest.fixture
async def admin(session_factory) -> User:
    async with session_factory() as session:
        user = User(
            email="admin@test.com",
            full_name="Test Admin",
            hashed_password=hash_password("password123"),
            role=Role.ADMIN,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture
def admin_headers(admin: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(admin.id))}"}


@pytest.fixture
def make_staff(session_factory) -> Callable:
    """Create a staff account with the given role and return auth headers."""
    counter = {"value": 0}

    async def _make(role: Role = Role.RECEPTIONIST) -> dict[str, str]:
        counter["value"] += 1
        async with session_factory() as session:
            user = User(
                email=f"{role.value}-{uuid.uuid4().hex[:8]}@test.com",
                full_name=f"Staff {counter['value']}",
                hashed_password=hash_password("password123"),
                role=role,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}

    return _make


@pytest.fixture
async def member(client: AsyncClient, admin_headers: dict[str, str]) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Test",
            "last_name": "Member",
            "phone": "09120000001",
            "email": "member@example.com",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def plan(client: AsyncClient, admin_headers: dict[str, str]) -> dict:
    response = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "Monthly", "duration_days": 30, "price": "50.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def membership(
    client: AsyncClient, admin_headers: dict[str, str], member: dict, plan: dict
) -> dict:
    response = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert response.status_code == 201, response.text
    return response.json()
