import logging
import time
from dataclasses import dataclass, field

from pydantic_ai.toolsets import WrapperToolset

log = logging.getLogger(__name__)
RETRY_AFTER = 300  # seconds before trying a dead server again


@dataclass
class Optional(WrapperToolset):
    """A server that cannot connect offers no tools, instead of breaking the app."""

    state: dict = field(default_factory=lambda: {"down_until": 0.0, "open": 0})

    def _failed(self, e: Exception) -> None:
        self.state["down_until"] = time.monotonic() + RETRY_AFTER
        log.warning("mcp: %s unavailable (%s), skipping its tools", self.wrapped.label, type(e).__name__)

    async def __aenter__(self):
        if time.monotonic() >= self.state["down_until"]:
            try:
                await self.wrapped.__aenter__()
                self.state["open"] += 1
            except Exception as e:
                self._failed(e)
        return self

    async def __aexit__(self, *args):
        if self.state["open"]:
            self.state["open"] -= 1
            return await self.wrapped.__aexit__(*args)
        return None

    async def get_tools(self, ctx):
        if time.monotonic() < self.state["down_until"]:
            return {}
        try:
            return await self.wrapped.get_tools(ctx)
        except Exception as e:
            self._failed(e)
            return {}