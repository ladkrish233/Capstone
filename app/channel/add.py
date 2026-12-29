import asyncio
import getpass
import os
import re
import sys

import asyncpg

from app.channel.apprise_channel import AppriseChannel
from app.channel.settings import seal


async def main(name: str, priority: int) -> None:
    url = getpass.getpass("Apprise URL (hidden): ").strip()
    AppriseChannel(name, url)  # stops here if the URL is bad
    if name == "telegram" and not re.fullmatch(r"tgram://\d+:[\w-]+/\d+", url):
        sys.exit("expected tgram://token/chat_id")
    conn = await asyncpg.connect(os.environ["DATABASE_URL"])
    try:
        await conn.execute(
            "insert into channel_settings (name, kind, config, priority) "
            "values ($1, 'apprise', $2, $3) "
            "on conflict (name) do update set config=$2, priority=$3",
            name, seal({"url": url}), priority)
    finally:
        await conn.close()
    print(f"saved channel {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m app.channel.add <name> [priority]")
    asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 100))