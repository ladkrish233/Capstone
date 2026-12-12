import httpx
from pipecat.frames.frames import ErrorFrame, TranscriptionFrame, TTSStoppedFrame
from pipecat.services.settings import STTSettings, TTSSettings
from pipecat.services.stt_service import SegmentedSTTService
from pipecat.services.tts_service import TTSService
from pipecat.utils.time import time_now_iso8601


class HostedSTT(SegmentedSTTService):
    wants_wav_segments=False
    segment_sample_rate=16000

    def __init__(self,*,url:str,key:str,client:httpx.AsyncClient,**kw):
        super().__init__(settings=STTSettings(model=None,language=None),**kw)
        self._url,self._key,self._client=url.rstrip("/"),key,client

    async def run_stt(self,audio:bytes):
        try:
            r = await self._client.post(f"{self._url}/transcribe",content=audio,headers={"X-STT-Key":self._key})
            r.raise_for_status()
            text=r.json().get("text","").strip()
        except Exception as e:
            yield ErrorFrame(error=f"stt failed : {e}")
            return 
        yield TranscriptionFrame(text,"user",time_now_iso8601()) if text  else None

class HostedTTS(TTSService):
    def __init__(self, *, url:str,key:str,client:httpx.AsyncClient,rate:int=22050,**kw):
        super().__init__(push_start_frame=True,push_stop_frames=True,sample_rate=rate,settings=TTSSettings(model=None,language=None,voice=None),**kw)
        self._url,self._key,self._client,self._rate=url.rstrip("/"),key,client,rate

    async def run_tts(self,text:str,context_id:str):
        try:
            async with self._client.stream("POST", f"{self._url}/speak/stream", json={"text": text},
                                           headers={"X-TTS-Key": self._key}) as r:
                if r.status_code!=200:
                    await r.aread()
                    raise RuntimeError(f"tts returned {r.status_code}")
                async for  f in self._stream_audio_frames_from_iterator(r.aiter_bytes(4096), in_sample_rate=self._rate, context_id=context_id):
                    yield f
        except Exception as e:
            yield ErrorFrame(error=f"tts failed : {e}")
            yield TTSStoppedFrame(context_id=context_id)