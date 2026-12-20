import asyncio

from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from app.mcp import mcp_caps


def fn(messages, info):
    rets = [str(p.content) for m in messages for p in m.parts if p.part_kind == "tool-return"]
    if not rets:
        print("tools the model sees:", sorted(t.name for t in info.function_tools))
        return ModelResponse(parts=[ToolCallPart("fetch_fetch", {"url": "https://example.com"})])
    print("tool result:", rets[0][:300])
    return ModelResponse(parts=[TextPart("done")])


agent = Agent(FunctionModel(fn), capabilities=mcp_caps())


async def go():
    async with agent:
        await agent.run("hi")


asyncio.run(go())