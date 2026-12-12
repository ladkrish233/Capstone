import asyncio
import logging

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    TranscriptionFrame,
    TTSSpeakFrame,
    VADUserStartedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pydantic_ai.exceptions import UsageLimitExceeded

from app.api.voice import fit

log=logging.getLogger(__name__)

class BrainProcessor(FrameProcessor):
    def __init__(self,brain,**kw):
        super().__init__(**kw)
        self.brain,self._speaking,self._waiter=brain,False,None

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        thinking=self._waiter and not self._waiter.done()
        if isinstance(frame,(BotStartedSpeakingFrame,BotStoppedSpeakingFrame)):
            self._speaking=isinstance(frame,BotStartedSpeakingFrame)
        elif isinstance(frame,VADUserStartedSpeakingFrame) and (self._speaking or thinking):
            if thinking:
                self._waiter.cancel()
            await self.broadcast_interruption()
        elif isinstance(frame,TranscriptionFrame) and direction==FrameDirection.DOWNSTREAM:
            if text:=frame.text.strip():
                self._waiter=self.create_task(self._reply(text))
            return
        await self.push_frame(frame,direction)

    async def _reply (self,text):
        run=asyncio.ensure_future(self.brain.ask(text))
        try:
            answer= (await asyncio.shield(run)).output
        except asyncio.CancelledError: 
            run.add_done_callback(lambda t: t.cancelled() or t.exception())
            raise
        except UsageLimitExceeded:
            answer = "I've reached my limit for now. Let's talk again a bit later."
        except Exception:
            log.exception("brain failed")
            answer = "Sorry, something went wrong. Please say that again."
        await self.push_frame(TTSSpeakFrame(fit(answer)))