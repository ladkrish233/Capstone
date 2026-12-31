import asyncio
import getpass
import os
import re
import sys

import asyncpg

from app.channel.settings import KINDS, seal


async def main(name: str, priority: int, kind: str) -> None:
    cls = KINDS[kind]
    cfg = {f: getpass.getpass(f"{f} (hidden): ").strip() for f in cls.FIELDS}
    cls(name, **cfg)  # stops here if a value is bad
    if name == "telegram" and not re.fullmatch(r"tgram://\d+:[\w-]+/\d+", cfg.get("url", "")):
        sys.exit("expected tgram://token/chat_id")
    conn = await asyncpg.connect(os.environ["DATABASE_URL"])
    try:
        await conn.execute(
            "insert into channel_settings (name, kind, config, priority) "
            "values ($1, $2, $3, $4) "
            "on conflict (name) do update set kind=$2, config=$3, priority=$4",
            name, kind, seal(cfg), priority)
    finally:
        await conn.close()
    print(f"saved channel {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(f"usage: python -m app.channel.add <name> [priority] [{'|'.join(KINDS)}]")
    a = sys.argv[1:] + ["100", "apprise"][len(sys.argv) - 2:]
    asyncio.run(main(a[0], int(a[1]), a[2]))