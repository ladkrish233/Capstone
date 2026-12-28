import asyncio
import logging

import httpx

from app import tracker
from app.channel.settings import unseal
from app.mcp.approval import is_yes

log=logging.getLogger(__name__)

logging.getLogger("httpx").setLevel(logging.WARNING)

async def owner() -> tuple[str, int] | None:
    for r in await tracker.enabled_channels():
        if r["name"] == "telegram":
            url = unseal(r["config"])["url"]
            token, chat = url.removeprefix("tgram://").split("?")[0].strip("/").split("/")[:2]
            return token, int(chat)
    return None


async def listen(brain, client: httpx.AsyncClient) -> None:
    me = await owner()
    if not me:
        return
    token, chat = me

    async def call(method: str, **params):
        r = await client.post(f"https://api.telegram.org/bot{token}/{method}", json=params)
        r.raise_for_status()
        return r.json()["result"]

    offset, asked_at, started = None, 0, False
    while True:
        try:
            if not started:  # skip messages sent while the app was off
                old = await call("getUpdates", offset=-1)
                offset = old[-1]["update_id"] + 1 if old else None
                started = True
            for u in await call("getUpdates", offset=offset, timeout=50):
                offset = u["update_id"] + 1
                m = u.get("message") or {}
                text = m.get("text", "").strip()
                if not text or m["from"]["id"] != chat:  # only you, in a private chat
                    continue
                if is_yes(text) and m["date"] < asked_at:
                    answer = "You sent that before I asked. Say it again."
                else:
                    try:
                        answer = (await brain.ask(text)).output
                    except Exception:
                        log.exception("brain failed")
                        answer = "Sorry, something went wrong."
                sent = await call("sendMessage", chat_id=chat, text=answer[:4096])
                asked_at = sent["date"]
        except Exception as e:
            # never log the exception itself: its message holds the token
            log.warning("telegram listener: %s", type(e).__name__)
            await asyncio.sleep(5)