import secrets
import time

from fastapi import APIRouter, Request, Response, WebSocket
from pipecat.runner.utils import parse_telephony_websocket
from pipecat.serializers.exotel import ExotelFrameSerializer
from pipecat.serializers.plivo import PlivoFrameSerializer
from pipecat.serializers.telnyx import TelnyxFrameSerializer
from pipecat.serializers.twilio import TwilioFrameSerializer
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams,
    FastAPIWebsocketTransport,
)

from app import tracker
from app.channel.settings import build_plan
from app.voice.session import run_pipeline

router=APIRouter()
TICKET_SECONDS = 120
_tickets : dict[str, tuple[float, str]] = {}

def new_ticket(greeting :str = "")->str:
    """A one-time password for one call. It is the only way into the websocket."""
    now=time.monotonic()
    for old in [t for t,(expires, _) in _tickets.items() if expires < now]:
        del _tickets[old]
    ticket=secrets.token_urlsafe(32)
    _tickets[ticket] = (now+TICKET_SECONDS,greeting)
    return ticket

def take_ticket(ticket : str) -> str | None :
    """The call's greeting, or None if the ticket is unknown, used or expired."""
    expires,greeting=_tickets.pop(ticket,(0.0,""))
    return greeting if expires > time.monotonic() else None 

def serializer(kind:str,data):
    """Pipecat's translator for this provider's audio messages."""
    sid =data.get("stream_id")
    if kind == "twilio":
        return TwilioFrameSerializer(sid,params=TwilioFrameSerializer.InputParams(auto_hang_up=False))
    if kind == "plivo":
        return PlivoFrameSerializer(sid,params=PlivoFrameSerializer.InputParams(auto_hang_up=False))
    if kind == "telnyx":
        codec = data.get("outbound_encoding") or "PCMU"   
        return TelnyxFrameSerializer(sid,codec,codec,params=TelnyxFrameSerializer.InputParams(auto_hang_up=False))
    if kind == "exotel":
        return ExotelFrameSerializer(sid)
    return None 

@router.post("/phone/incoming/{name}")
async def incoming(name: str, request: Request):
    """You call Friend: the provider asks here what to do with the call."""
    plan = build_plan(await tracker.enabled_channels())
    channel = next((c for c in plan if c.name == name and hasattr(c, "incoming")), None)
    reply = channel and channel.incoming(request.headers, (await request.body()).decode())
    if not reply:
        return Response(status_code=403)
    return Response(reply, media_type="application/xml")

@router.websocket("/phone/{ticket}")
async def phone(websocket:WebSocket,ticket:str):
    greeting = take_ticket(ticket)
    if greeting is None:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    kind,data = await parse_telephony_websocket(websocket)
    translator = serializer(kind,data)
    if translator is None:
        await websocket.close(code=1003)
        return
    transport = FastAPIWebsocketTransport(websocket,FastAPIWebsocketParams(
        audio_in_enabled=True, audio_out_enabled=True,
        add_wav_header=False, serializer=translator))
    app = websocket.app
    await run_pipeline(transport,app.state.brain,app.state.http,greeting)
