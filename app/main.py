import asyncio
import logging
import contextlib
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import tracker
from app import scheduler
from app.api.chat import router as chat_router
from app.api.reminders import router as reminder_router
from app.api.voice import router as voice_router
from app.api.warmup import router as warmup_router
from app.harness.brain import Brain
from app.harness.telemetry import setup_telemetry
from app.pool import make_pool
from app.voice.rtc import router as rtc_router
from app.api.facts import router as facts_router


logger = logging.getLogger(__name__)

async def notify(r: dict) -> None:
    logger.info("REMINDER: %s", r["title"])

@asynccontextmanager
async def lifespan(app:FastAPI):
    setup_telemetry()  # before Brain so agents are instrumented
    app.state.pool=await make_pool()
    tracker.set_pool(app.state.pool)
    app.state.brain=Brain(app.state.pool)
    # One client for the app's lifetime: connections to STT/TTS are reused.
    app.state.http=httpx.AsyncClient(timeout=60)
    app.state.sched=asyncio.create_task(scheduler.run(notify))
    async with app.state.brain.agent:
        yield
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


@app.get("/health")
def health():
    return {"status": "ok"}


# Must be last: a mount at "/" matches every path registered after it.
app.mount("/",StaticFiles(directory="static",html=True),name="static")
