import asyncio
import logging
from datetime import datetime,timezone

from app import tracker

log=logging.getLogger(__name__)

async def run(notify,interval=30,clock=lambda:datetime.now(timezone.utc)):
    while True:
        try:
            for r in await tracker.tick(clock()):
                try:
                    await notify(r)
                except Exception:
                    log.exception("notify failed for reminder %s", r["id"])
                    await tracker.release(r["id"])
        except tracker.DB_ERRORS:
            log.exception("scheduler tick failed")
        await asyncio.sleep(interval)

