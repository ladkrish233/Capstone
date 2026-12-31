import apprise

from app.channel.base import Result, State


class AppriseChannel:
    FIELDS = ("url",)
    def __init__(self,name: str, url: str):
        self.name = name
        self._ap = apprise.Apprise()
        if not self._ap.add(url):
            raise ValueError(f"channel {name}: not a valid Apprise URL")
    
    async def send(self,attempt_id:str,text:str)->Result:
        ok=await self._ap.async_notify(title="Friend",body=text)
        return Result(
            State.ACCEPTED if ok else State.RETRYABLE,
            raw = "sent" if ok else "apprise returned False",
        )