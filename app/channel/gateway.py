import asyncio
import logging
from uuid import uuid4

from app import tracker
from app.channel.base import Result, State

log=logging.getLogger(__name__)
TIMEOUT=15

class Undelivered(Exception):
    """Every channel failed for sure. The scheduler releases the reminder and tries again."""

from app.channel.base import Channel


async def deliver(reminder: dict, plan: list[Channel], store=tracker) -> bool:
    """Try each channel in order. True = one accepted. Raises Undelivered if all failed for sure."""
    maybe_sent=False
    for ch in plan:
        attempt_id=uuid4().hex
        await store.start_attempt(attempt_id,reminder['id'],ch.name)
        try:
            res=await asyncio.wait_for(ch.send(attempt_id, reminder["title"]), TIMEOUT)
        except TimeoutError:
            res = Result(State.UNKNOWN, raw="timeout")
        except Exception as e:
            log.exception("channel %s failed", ch.name)
            res = Result(State.RETRYABLE,raw=repr(e)[:200])
        await store.finish_attempt(attempt_id,res.state,res.provider_id,res.raw)
        if res.state is State.ACCEPTED:
            return True
        maybe_sent=maybe_sent or res.state is State.UNKNOWN
    if maybe_sent:
        return False
    raise Undelivered(f"no channel accepted reminder {reminder['id']}")
