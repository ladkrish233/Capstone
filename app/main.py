import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import scheduler, tracker
from app.api.chat import router as chat_router
from app.api.facts import router as facts_router
from app.api.reminders import router as reminder_router
from app.api.voice import router as voice_router
from app.api.warmup import router as warmup_router
from app.channel.gateway import deliver
from app.channel.settings import build_plan
from app.channel.telegram_in import listen
from app.harness.brain import Brain
from app.harness.telemetry import setup_telemetry
from app.pool import make_pool
from app.voice.phone import router as phone_router
from app.voice.rtc import router as rtc_router

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    viewer = setup_telemetry()  # before Brain so agents are instrumented
    app.state.pool = await make_pool()
    tracker.set_pool(app.state.pool)
    app.state.brain = Brain(app.state.pool)
    # One client for the app's lifetime: connections to STT/TTS are reused.
    app.state.http = httpx.AsyncClient(timeout=60)
    app.state.sched = asyncio.create_task(scheduler.run(notify))
    async with app.state.brain.agent:
        app.state.tg = asyncio.create_task(listen(app.state.brain, app.state.http))
        app.state.tg.add_done_callback(
            lambda t: t.cancelled() or not t.exception()
            or logger.error("telegram stopped: %s", type(t.exception()).__name__))
        yield
        app.state.tg.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await app.state.tg
    viewer.terminate()
    app.state.sched.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await app.state.sched
    await app.state.http.aclose()
    tracker.set_pool(None)
    await app.state.pool.close()


app = FastAPI(lifespan=lifespan)

app.include_router(warmup_router)
app.include_router(voice_router)
app.include_router(chat_router)
app.include_router(reminder_router)
app.include_router(rtc_router)
app.include_router(facts_router)
app.include_router(phone_router)

@app.get("/health")
def health():
    return {"status": "ok"}


# Must be last: a mount at "/" matches every path registered after it.
app.mount("/",StaticFiles(directory="static",html=True),name="static")

MAX_ATTEMPTS = 6


async def notify(r: dict) -> None:
    plan = build_plan(await tracker.enabled_channels())
    if not plan:
        logger.info("REMINDER: %s", r["title"])
        return
    if await tracker.attempt_count(r["id"]) >= MAX_ATTEMPTS:
        logger.error("giving up on reminder %s", r["id"])
        return
    await deliver(r, plan)