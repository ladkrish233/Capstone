import asyncio
import time

from fastmcp import Client

from app.mcp.auth import AUTH
from app.mcp.config import load


async def main():
    s = load()["beehive"]
    async with Client(s.url, auth=AUTH[s.auth]("beehive")) as c:
        for i in range(3):
            t = time.perf_counter()
            await c.call_tool("get_leave_balance", {})
            print(f"call {i + 1}: {time.perf_counter() - t:.1f}s")


asyncio.run(main())