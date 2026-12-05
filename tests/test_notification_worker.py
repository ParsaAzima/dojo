import asyncio

from sqlalchemy import select

from app.core.utils import utcnow
from app.models.enums import NotificationChannel, NotificationStatus
from app.models.notification import Notification
from app.services.notifications import PipelineReport
from app.workers import notifications as worker


def _pending(body: str = "queued body") -> Notification:
    return Notification(
        channel=NotificationChannel.SMS,
        recipient="09127000000",
        body=body,
        template="manual",
        status=NotificationStatus.PENDING,
        scheduled_at=utcnow(),
    )


async def test_run_once_delivers_the_outbox(session_factory, monkeypatch) -> None:
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    async with session_factory() as session:
        session.add(_pending())
        await session.commit()

    report = await worker.run_once()
    assert report.delivered == 1
    assert report.failed == 0

    async with session_factory() as session:
        row = (await session.execute(select(Notification))).scalar_one()
    assert row.status is NotificationStatus.SENT
    assert row.provider_message_id.startswith("console-")


async def test_run_forever_polls_until_stopped(monkeypatch) -> None:
    stop = asyncio.Event()
    cycles: list[int] = []

    async def fake_run_once() -> PipelineReport:
        cycles.append(len(cycles) + 1)
        if len(cycles) >= 2:
            stop.set()
        return PipelineReport()

    monkeypatch.setattr(worker, "run_once", fake_run_once)
    await asyncio.wait_for(
        worker.run_forever(stop=stop, poll_seconds=0.01), timeout=2
    )

    assert len(cycles) == 2


async def test_run_forever_survives_a_failed_cycle(monkeypatch, caplog) -> None:
    stop = asyncio.Event()
    calls: list[int] = []

    async def flaky_run_once() -> PipelineReport:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            raise RuntimeError("database went away")
        stop.set()
        return PipelineReport(delivered=1)

    monkeypatch.setattr(worker, "run_once", flaky_run_once)
    with caplog.at_level("ERROR", logger=worker.__name__):
        await asyncio.wait_for(
            worker.run_forever(stop=stop, poll_seconds=0.01), timeout=2
        )

    assert len(calls) == 2
    assert "Notification pipeline cycle failed" in caplog.text


async def test_run_forever_exits_immediately_when_already_stopped(
    monkeypatch,
) -> None:
    stop = asyncio.Event()
    stop.set()
    called = False

    async def fake_run_once() -> PipelineReport:
        nonlocal called
        called = True
        return PipelineReport()

    monkeypatch.setattr(worker, "run_once", fake_run_once)
    await asyncio.wait_for(
        worker.run_forever(stop=stop, poll_seconds=0.01), timeout=2
    )
    assert called is False
