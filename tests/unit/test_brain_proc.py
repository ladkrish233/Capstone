"""Run: uv run python -m pytest tests/test_brain_proc.py -q   (no LLM or pipeline needed)"""
import asyncio
from types import SimpleNamespace

from pipecat.frames.frames import TTSSpeakFrame
from pydantic_ai.exceptions import UsageLimitExceeded

from app.voice.brain_proc import BrainProcessor


class FakeBrain:
    def __init__(self, result=None, error=None, delay=0):
        self.result, self.error, self.delay = result, error, delay

    async def ask(self, text):
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return SimpleNamespace(output=self.result)


def spoken(brain, text="hi", cancel_after=None):
    """Run _reply once and return the texts it pushed to TTS."""
    out = []

    async def go():
        proc = BrainProcessor(brain)

        async def push(frame, direction=None):
            out.append(frame)

        proc.push_frame = push
        task = asyncio.ensure_future(proc._reply(text))
        if cancel_after is not None:
            await asyncio.sleep(cancel_after)
            task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    return [f.text for f in out if isinstance(f, TTSSpeakFrame)]


def test_answer_is_spoken():
    assert spoken(FakeBrain(result="Hello there")) == ["Hello there"]


def test_usage_limit_gives_limit_message():
    out = spoken(FakeBrain(error=UsageLimitExceeded("too many")))
    assert "limit" in out[0]


def test_other_error_gives_sorry_message():
    out = spoken(FakeBrain(error=RuntimeError("boom")))
    assert "went wrong" in out[0]


def test_cancelled_reply_speaks_nothing():
    assert spoken(FakeBrain(result="late", delay=1), cancel_after=0.05) == []
