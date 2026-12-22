"""Call one allowed tool: uv run --env-file .env python -m tests.checks.call_tool <server> <tool> ['{"json":"args"}']"""

import asyncio
import json
import sys

from fastmcp import Client

from app.mcp.auth import AUTH
from app.mcp.config import load


async def main(name: str, tool: str, args: dict) -> None:
    s = load()[name]
    if tool not in s.allow:
        sys.exit(f"{tool} is not in the allow list of {name}")
    async with Client(s.url, auth=AUTH[s.auth](name)) as c:
        r = await c.call_tool(tool, args)
        print(str(r.content)[:500])


asyncio.run(main(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}))



