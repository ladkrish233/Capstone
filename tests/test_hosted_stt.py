"""Run: uv run python -m pytest tests/test_hosted_stt.py -q   (no real service needed)"""
import asyncio

import httpx

from app.voice.hosted import HostedSTT


def make(handler):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return HostedSTT(url="http://stt/", key="k", client=client)


async def frames(stt, audio=b"\x01\x02" * 100):
    return [f async for f in stt.run_stt(audio)]


def test_text_becomes_a_frame():
    seen = {}

    def h(req):
        seen.update(url=str(req.url), key=req.headers["x-stt-key"], body=req.content)
        return httpx.Response(200, json={"text": " namaste "})

    out = asyncio.run(frames(make(h)))
    assert out[0].text == "namaste"
    assert seen["url"] == "http://stt/transcribe"      # no double slash
    assert seen["key"] == "k"
    assert seen["body"] == b"\x01\x02" * 100            # raw audio, unchanged


def test_silence_gives_none():
    out = asyncio.run(frames(make(lambda r: httpx.Response(200, json={"text": ""}))))
    assert out == [None]


def test_service_error_gives_error_frame():
    out = asyncio.run(frames(make(lambda r: httpx.Response(500))))
    assert type(out[0]).__name__ == "ErrorFrame"
