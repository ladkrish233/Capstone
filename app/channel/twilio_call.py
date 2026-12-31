from xml.sax.saxutils import escape

import httpx

from app.channel.base import Result, State

API = "https://api.twilio.com/2010-04-01/Accounts"

class TwilioCall:
    FIELDS=("sid", "token", "from_number", "to")

    def __init__(self,name : str , sid : str ,token : str , from_number : str , to : str):
        if not (sid.startswith("AC") and sid.isalnum() and from_number.startswith("+") and to.startswith("+")):
            raise ValueError(f"channel {name}: sid starts with AC, numbers start with +")
        self.name,self.sid,self.token,self.from_number,self.to = name,sid,token,from_number,to

    async def send(self, attempt_id: str, text: str)->Result:
        say = f"<Say>{escape(text)}</Say>"
        data = {"To":self.to,"From":self.from_number,"Twiml": f"<Response>{say}<Pause length='1'/>{say}</Response>"}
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
