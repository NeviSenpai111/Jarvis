from __future__ import annotations

import asyncio
import logging
import signal

import numpy as np

from voiceassistant.actions import default_handlers
from voiceassistant.actions.base import ActionContext, Response
from voiceassistant.audio.capture import AudioCapture
from voiceassistant.audio.playback import Earcons, play_pcm
from voiceassistant.audio.vad import SileroVAD, UtteranceCollector
from voiceassistant.config import Config, load_config
from voiceassistant.dispatcher import Dispatcher
from voiceassistant.logging_setup import setup_logging
from voiceassistant.nlu import NLU
from voiceassistant.notify import notify
from voiceassistant.scheduler import Scheduler
from voiceassistant.state import State, StateMachine
from voiceassistant.storage import ScheduledItem, Storage
from voiceassistant.stt import Transcriber
from voiceassistant.tts import PiperTTS
from voiceassistant.wake import WakeDetector

log = logging.getLogger(__name__)


class Assistant:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.state = StateMachine()
        self.capture = AudioCapture(
            sample_rate=config.audio.sample_rate,
            frame_ms=config.audio.frame_ms,
            device=config.audio.input_device,
        )
        self.wake = WakeDetector(
            phrase=config.wake.phrase,
            threshold=config.wake.threshold,
            cooldown_seconds=config.wake.cooldown_seconds,
        )
        self.vad = SileroVAD()
        self.stt = Transcriber(
            model=config.stt.model,
            device=config.stt.device,
            compute_type=config.stt.compute_type,
            language=config.stt.language,
        )
        self.nlu = NLU(
            host=config.nlu.ollama_host,
            model=config.nlu.model,
            timeout_seconds=config.nlu.timeout_seconds,
            app_aliases=config.actions.app_aliases,
        )
        self.tts = PiperTTS(
            voice_model=config.tts.voice_model,
            models_dir=config.models_dir,
            speed=config.tts.speed,
        )
        self.earcons = Earcons(device=config.audio.output_device)
        self.storage = Storage(config.storage.db_path)
        self.action_ctx = ActionContext(config=config, storage=self.storage)
        self.dispatcher = Dispatcher(default_handlers(), self.action_ctx)
        self.scheduler = Scheduler(self.storage, on_fire=self._on_scheduled)
        self._collector: UtteranceCollector | None = None

    async def _earcon(self, name: str) -> None:
        """Play an earcon with the mic muted, so the tone doesn't leak back
        in and refire the wake-word model."""
        fn = getattr(self.earcons, name)
        self.capture.mute()
        try:
            await fn()
        finally:
            self.capture.unmute()

    async def _go_idle(self) -> None:
        """Return to IDLE and clear any stale wake-detector state so residual
        audio from the just-finished interaction can't refire wake."""
        self.wake.reset()
        await self.state.transition(State.IDLE)

    async def _on_scheduled(self, item: ScheduledItem) -> None:
        if item.kind == "timer":
            title, body, spoken = "Timer", "Your timer is up.", "Your timer is up."
        else:
            title = "Reminder"
            body = item.text or ""
            spoken = item.text or "Reminder."
        await notify(title, body, urgency="critical")
        await self._speak(spoken)

    # Hard cap on a single user interaction. If we're still stuck in
    # _do_process_utterance after this many seconds, something downstream
    # hung (playerctl on D-Bus, piper subprocess, sd.play on PipeWire) —
    # kill it and recover to IDLE so the user isn't permanently locked out.
    _UTTERANCE_TIMEOUT_SECONDS = 60.0

    async def _speak(self, text: str) -> None:
        if not self.config.tts.enabled or not text.strip():
            return
        await self.state.transition(State.SPEAKING)
        self.capture.mute()
        try:
            log.info("tts: synthesizing %d chars", len(text))
            pcm = await self.tts.synthesize(text)
            log.info("tts: synthesized %d samples", pcm.size)
            if pcm.size:
                await play_pcm(pcm, self.tts.sample_rate, device=self.config.audio.output_device)
                log.info("tts: playback done")
        finally:
            self.capture.unmute()
            await self._go_idle()

    async def _do_process_utterance(self, pcm: np.ndarray) -> None:
        transcript = await self.stt.transcribe(pcm, self.config.audio.sample_rate)
        log.info("transcript: %r", transcript)

        if not transcript:
            await self._earcon("error")
            return

        intent = await self.nlu.parse(transcript)
        log.info("intent: %s slots=%s", intent.name, intent.slots)
        log.info("dispatching to handler")
        response: Response = await self.dispatcher.dispatch(intent)
        log.info("dispatch returned ok=%s text=%r", response.ok, response.text)

        if response.ok:
            await self._earcon("done")
            await notify("✓", response.text)
        else:
            await self._earcon("error")
            await notify("✕", response.text, urgency="low")

        await self._speak(response.text)

    async def _process_utterance(self, pcm: np.ndarray) -> None:
        try:
            await asyncio.wait_for(
                self._do_process_utterance(pcm),
                timeout=self._UTTERANCE_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            log.error(
                "utterance processing exceeded %.0fs; forcing recovery",
                self._UTTERANCE_TIMEOUT_SECONDS,
            )
            await self._earcon("error")
        except Exception as exc:
            log.exception("process_utterance failed: %s", exc)
            await self._earcon("error")
        finally:
            if self.state.state != State.SPEAKING:
                await self._go_idle()

    async def _audio_loop(self) -> None:
        """Single consumer of mic frames; drives the whole state machine.

        Wrapped per-iteration so one bad frame can't kill the loop. If that
        happened Jarvis would go permanently deaf with no recovery path."""
        async for frame in self.capture.frames():
            try:
                await self._handle_frame(frame)
            except Exception:
                log.exception("audio loop iteration failed; resetting state")
                self._collector = None
                await self._go_idle()

    async def _handle_frame(self, frame: np.ndarray) -> None:
        current = self.state.state

        if current == State.IDLE:
            if self.wake.feed(frame):
                await self.state.transition(State.LISTENING)
                await self._earcon("wake")
                await notify("Listening…", urgency="low")
                self._collector = UtteranceCollector(
                    self.vad,
                    sample_rate=self.config.audio.sample_rate,
                    max_seconds=self.config.audio.max_utterance_seconds,
                    end_silence_ms=self.config.audio.end_silence_ms,
                )
            return

        if current == State.LISTENING:
            # The collector can be None for a frame or two right after we
            # hand off to _process_utterance — until that task gets a turn
            # to run. Drop those frames instead of asserting.
            if self._collector is None:
                return
            self._collector.feed(frame)
            if not self._collector.done:
                return
            pcm = self._collector.pcm
            saw_speech = self._collector.saw_speech
            self._collector = None
            if not saw_speech or pcm.size == 0:
                await self._earcon("error")
                await self._go_idle()
                return
            # Transition synchronously here (not inside the spawned task) so
            # any frames already queued by the PortAudio callback route to
            # the "discard" branch below instead of re-entering LISTENING
            # with a None collector.
            await self.state.transition(State.THINKING)
            asyncio.create_task(self._process_utterance(pcm))
            return

        # THINKING / SPEAKING — discard incoming frames.

    async def start(self) -> None:
        log.info("starting voiceassistant")
        await self.storage.open()
        await asyncio.to_thread(self.stt.load)
        await self.capture.start()

        scheduler_task = asyncio.create_task(self.scheduler.run(), name="scheduler")
        audio_task = asyncio.create_task(self._audio_loop(), name="audio-loop")

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)

        await stop.wait()
        log.info("shutting down")

        for task in (scheduler_task, audio_task):
            task.cancel()
        await asyncio.gather(scheduler_task, audio_task, return_exceptions=True)
        await self.capture.stop()
        await self.storage.close()


def run() -> None:
    config = load_config()
    setup_logging(config.logging.level)
    assistant = Assistant(config)
    asyncio.run(assistant.start())


if __name__ == "__main__":
    run()
