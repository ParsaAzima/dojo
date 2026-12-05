from httpx import AsyncClient
from sqlalchemy import text

from app.core.health import head_revision, readiness_report


async def test_readiness_reports_missing_migration_table(
    client: AsyncClient,
) -> None:
    response = await client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["database"]["ok"] is True
    assert body["migration"]["current"] is None
    assert body["migration"]["up_to_date"] is False


async def test_readiness_requires_the_head_revision(session_factory) -> None:
    head = head_revision()
    assert head is not None

    async with session_factory() as session:
        await session.execute(
            text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        )
        await session.commit()

        pending = await readiness_report(session)
        assert pending["status"] == "not_ready"
        assert pending["migration"]["head"] == head

        await session.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
            {"revision": head},
        )
        await session.commit()

        ready = await readiness_report(session)

    assert ready["status"] == "ready"
    assert ready["migration"]["current"] == head
    assert ready["migration"]["up_to_date"] is True


async def test_readiness_endpoint_returns_ready_when_migrated(
    client: AsyncClient, session_factory
) -> None:
    head = head_revision()
    async with session_factory() as session:
        await session.execute(
            text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        )
        await session.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
            {"revision": head},
        )
        await session.commit()

    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
