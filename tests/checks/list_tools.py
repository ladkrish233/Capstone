import asyncio
import sys

from fastmcp import Client


async def go(url):
    async with Client(url, auth="oauth") as c:
            for t in await c.list_tools():
                print(t.name, "|", (t.description or "")[:100].replace("\n", " "))


asyncio.run(go(sys.argv[1]))