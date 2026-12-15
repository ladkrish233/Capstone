import asyncio

from fastapi import APIRouter, Header, Request
from pipecat.transports.smallwebrtc.request_handler import (
    SmallWebRTCPatchRequest,
    SmallWebRTCRequest,
    SmallWebRTCRequestHandler,
)

from app.security import check_key
from app.voice.session import run_session

router=APIRouter()
handler=SmallWebRTCRequestHandler()
_sessions:set[asyncio.Task] = set()

@router.post("/api/offer")
async def offer(req:SmallWebRTCRequest,request:Request,x_api_key:str | None =Header(default=None)):
    check_key(x_api_key,"API_KEY")
    app=request.app

    async def start(connection):
        t=asyncio.create_task(run_session(connection,app.state.brain,app.state.http))
        _sessions.add(t)
        t.add_done_callback(_sessions.discard)

    return await handler.handle_web_request(request=req, webrtc_connection_callback=start)


@router.patch("/api/offer")
async def ice(req: SmallWebRTCPatchRequest, x_api_key: str | None = Header(default=None)):
    check_key(x_api_key, "API_KEY")
    await handler.handle_patch_request(req)
    return {"status": "success"}