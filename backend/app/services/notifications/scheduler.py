"""
Background Async Reminder Scheduler
Phase 7 | Feature 47: Polls due ApplicationReminders & ScheduledReminders on FastAPI lifespan.
"""

import asyncio
import logging
from typing import Optional

from app.core.config import settings
from app.database.session import SessionLocal
from app.services.notifications.service import notification_service

logger = logging.getLogger(__name__)

_scheduler_task: Optional[asyncio.Task[None]] = None


async def _scheduler_loop() -> None:
    interval = max(5, int(settings.NOTIFICATION_POLL_INTERVAL_SECONDS))
    logger.info("Notification reminder scheduler started (interval=%ds)", interval)
    while True:
        try:
            def _run_once() -> None:
                db = SessionLocal()
                try:
                    notification_service.process_due_reminders(db)
                finally:
                    db.close()

            await asyncio.to_thread(_run_once)
        except asyncio.CancelledError:
            logger.info("Notification reminder scheduler stopping.")
            raise
        except Exception as exc:
            logger.warning("Notification scheduler tick error: %s", exc)
        await asyncio.sleep(interval)


def start_notification_scheduler() -> None:
    global _scheduler_task
    if not settings.NOTIFICATION_SCHEDULER_ENABLED:
        return
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())


async def stop_notification_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
    _scheduler_task = None
