import os

import httpx
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.task import PipelineParams, PipelineWorker
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.workers.runner import WorkerRunner

from app.voice.brain_proc import BrainProcessor
from app.voice.hosted import HostedSTT, HostedTTS


async def run_session(connection,brain,client:httpx.AsyncClient):
    env=os.environ
    rate=int(env.get("TTS_RATE","22050"))
    transport=SmallWebRTCTransport(connection,TransportParams(audio_in_enabled=True,audio_out_enabled=True))
    task=PipelineWorker(
        Pipeline([
            transport.input(),
            VADProcessor(vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.8))),
            HostedSTT(url=env["STT_URL"],key=env["STT_KEY"],client=client),
            BrainProcessor(brain),
            HostedTTS(url=env["TTS_URL"],key=env["TTS_KEY"],client=client,rate=rate),
            transport.output()
        ]),
        params=PipelineParams(audio_in_sample_rate=16000, audio_out_sample_rate=rate),
    )

    @transport.event_handler("on_client_disconnected")
    async def _bye(_t, _c):
        await task.cancel()          # browser closed: stop the pipeline

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(task)
    await runner.run()