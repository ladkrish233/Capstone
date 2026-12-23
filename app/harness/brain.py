import asyncio
from types import SimpleNamespace

from pydantic_ai import DeferredToolRequests, UsageLimits
from pydantic_ai_harness.step_persistence import PostgresStepStore

from app.agent import build_agent
from app.harness.capabilities import build_capabilities
from app.harness.config import MODEL
from app.harness.sessions import load_history, today_id
from app.mcp.approval import decide, is_yes
from app.models import Turn

LIMITS=UsageLimits(request_limit=10,tool_calls_limit=14)
OUT = [str, DeferredToolRequests]


class Brain:
    def __init__(self,pool):
        self.store=PostgresStepStore(pool,table="friends_steps")
        self.caps=build_capabilities(self.store,pool)
        self.agent=build_agent(MODEL,self.caps)
        self._lock=asyncio.Lock()
        self._pending = None


    async def ask(self,message:str):
        seen= self._pending
        async with self._lock:
            conv = today_id()
            kw = {"conversation_id": conv, "usage_limits": LIMITS, "deps": Turn(message), "output_type": OUT}            
            if self._pending:
                said = message if self._pending is seen else ""
                req, msgs = self._pending
                self._pending = None
                r = await self.agent.run(None if is_yes(said) else message,
                                         message_history=msgs,
                                         deferred_tool_results=decide(req,said),**kw)
            else:
                r = await self.agent.run(message, message_history=await load_history(self.store, conv), **kw)
            if isinstance(r.output,DeferredToolRequests):
                c=r.output.approvals[0]
                self._pending = (r.output,r.all_messages())
                return SimpleNamespace(output=f"Confirm {c.tool_name} {c.args}? Say yes or no.")
            return r

