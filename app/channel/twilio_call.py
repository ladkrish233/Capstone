import base64
import hashlib
import hmac
from collections.abc import Mapping
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape, quoteattr

import httpx

from app.channel.base import Result, State

API = "https://api.twilio.com/2010-04-01/Accounts"


class TwilioCall:
    FIELDS = ("sid", "token", "from_number", "to", "public_url")

    def __init__(self, name: str, sid: str, token: str, from_number: str, to: str,
                 public_url: str = ""):
        if not (sid.startswith("AC") and sid.isalnum() and from_number.startswith("+")
                and to.startswith("+")):
            raise ValueError(f"channel {name}: sid starts with AC, numbers start with +")
        if public_url and not public_url.startswith("https://"):
            raise ValueError(f"channel {name}: public_url starts with https://")
        self.name, self.sid, self.token = name, sid, token
        self.from_number, self.to = from_number, to
        self.public_url = public_url.rstrip("/")

    def _talk(self, greeting: str) -> str:
        """TwiML that connects the call to Friend's voice websocket."""
        from app.voice.phone import new_ticket  # here: phone.py imports this module

        url = f"wss://{self.public_url.removeprefix('https://')}/phone/{new_ticket(greeting)}"
        return f"<Response><Connect><Stream url={quoteattr(url)}/></Connect></Response>"

    def _twiml(self, text: str) -> str:
        if self.public_url:
            return self._talk(text)
        say = f"<Say>{escape(text)}</Say>"
        return f"<Response>{say}<Pause length='1'/>{say}</Response>"

    def incoming(self, headers: Mapping[str, str], body: str) -> str | None:
        """TwiML for a call to Friend, or None unless Twilio signed it and it is your number."""
        if not self.public_url:
            return None
        params = dict(parse_qsl(body, keep_blank_values=True))
        signed = f"{self.public_url}/phone/incoming/{self.name}" + "".join(
            k + params[k] for k in sorted(params))
        mac = hmac.new(self.token.encode(), signed.encode(), hashlib.sha1).digest()
        signature = headers.get("x-twilio-signature", "")
        if not hmac.compare_digest(base64.b64encode(mac), signature.encode()):
            return None
        if params.get("From") != self.to:
            return None
        return self._talk("Hi, it's Friend. How can I help?")

    async def send(self, attempt_id: str, text: str) -> Result:
        data = {"To": self.to, "From": self.from_number, "Twiml": self._twiml(text)}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(f"{API}/{self.sid}/Calls.json", data=data,
                                      auth=(self.sid, self.token))
        except httpx.ReadTimeout:  # Twilio may have placed the call
            return Result(State.UNKNOWN, raw="timeout")
        if r.status_code == 201:
            return Result(State.ACCEPTED, provider_id=r.json()["sid"], raw="queued")
        retry = r.status_code == 429 or r.status_code >= 500
        return Result(State.RETRYABLE if retry else State.PERMANENT,
                      raw=f"{r.status_code} {r.text[:150]}")