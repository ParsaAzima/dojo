"""Background worker that drains the notification outbox.

Run it alongside the API, as a separate process or container::

    uv run python -m app.workers.notifications

Each cycle generates due reminders and delivers the pending rows, so provider
latency and failures happen here instead of inside HTTP request handlers.
"""

import asyncio
import logging

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.notifications import PipelineReport, run_pipeline

logger = logging.getLogger(__name__)


async def run_once() -> PipelineReport:
    """Generate due reminders and deliver the outbox exactly once."""
    async with SessionLocal() as db:
        return await run_pipeline(db)


async def run_forever(
    *,
    stop: asyncio.Event | None = None,
    poll_seconds: float | None = None,
) -> None:
    """Poll the pipeline until ``stop`` is set or the task is cancelled."""
    stop = stop or asyncio.Event()
    interval = (
        settings.notification_poll_seconds if poll_seconds is None else poll_seconds
    )

    while not stop.is_set():
        try:
            report = await run_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            # A bad cycle (database blip, provider bug) must never kill the worker.
            logger.exception("Notification pipeline cycle failed")
        else:
            if (
                report.membership_reminders
                or report.payment_reminders
                or report.delivered
                or report.failed
            ):
                logger.info(
                    "Notification cycle: reminders=%d/%d delivered=%d failed=%d",
                    report.membership_reminders,
                    report.payment_reminders,
                    report.delivered,
                    report.failed,
                )

        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            continue


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run_forever())
    except KeyboardInterrupt:
        logger.info("Notification worker stopped")


if __name__ == "__main__":
    main()
