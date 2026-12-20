"""One-time sign-in: uv run --env-file .env python -m app.mcp.login <server name>"""

import asyncio
import sys

from fastmcp import Client

from app.mcp.auth import AUTH
from app.mcp.config import load


async def main(name: str) -> None:
    s = load()[name]
    if not s.auth:
        sys.exit(f"{name} has no auth set in servers.json")
    async with Client(s.url, auth=AUTH[s.auth](name)) as c:
        print("signed in. tools:", [t.name for t in await c.list_tools()])


asyncio.run(main(sys.argv[1]))