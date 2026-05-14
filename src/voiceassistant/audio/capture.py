from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)


class AudioCapture:
    """Continuously captures mono int16 PCM frames from the default input.

    Frames are pushed onto an asyncio.Queue; consumers `async for` over them.
    PortAudio runs the callback on its own thread; we marshal frames into the
    asyncio loop via `call_soon_threadsafe`.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_ms: int = 80,
        device: str | int | None = None,
        queue_size: int = 32,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_size = sample_rate * frame_ms // 1000
        self.device = device
        self._queue: asyncio.Queue[np.ndarray] = asyncio.Queue(maxsize=queue_size)
        self._stream: sd.InputStream | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._muted = False

    def mute(self) -> None:
        """Drop incoming audio (used while TTS is playing)."""
        self._muted = True

    def unmute(self) -> None:
        self._muted = False
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            # PortAudio surfaces device disruptions (overflow / input
            # underflow / device removed) here. Surface at WARNING so we
            # can tell if launching another app kicked our mic stream.
            log.warning("input status: %s", status)
        if self._muted or self._loop is None:
            return
        pcm = indata[:, 0].copy()
        try:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, pcm)
        except asyncio.QueueFull:
            log.warning("audio queue full; dropping frame")

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.frame_size,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()
        log.info(
            "audio capture started (%d Hz, %d-sample frames, device=%s)",
            self.sample_rate,
            self.frame_size,
            self.device or "default",
        )

    async def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    async def frames(self) -> AsyncIterator[np.ndarray]:
        while True:
            yield await self._queue.get()
