import asyncio
import json
import os
import time

import asyncpg


def load(v):
    v = json.loads(v) if isinstance(v, str) else v
    return v.get("value", v) if isinstance(v, dict) else v


async def main():
    c = await asyncpg.connect(os.environ["DATABASE_URL"])
    for r in await c.fetch("select collection, value from mcp_oauth"):
        v = load(r["value"])
        if r["collection"] == "mcp-oauth-token":
            print("has access_token:", bool(v.get("access_token")))
            print("has refresh_token:", bool(v.get("refresh_token")))
            print("expires_in (seconds):", v.get("expires_in"))
        if r["collection"] == "mcp-oauth-token-expiry":
            print("access token valid for another (seconds):", int(v["expires_at"] - time.time()))
    await c.close()


asyncio.run(main())