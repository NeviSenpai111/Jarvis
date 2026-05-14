from __future__ import annotations

import asyncio
import logging

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)


def _tone(freq: float, ms: int, sample_rate: int, amp: float = 0.18) -> np.ndarray:
    n = int(sample_rate * ms / 1000)
    t = np.arange(n) / sample_rate
    wave = np.sin(2 * np.pi * freq * t) * amp
    # gentle linear fade in/out (5 ms)
    fade = int(sample_rate * 0.005)
    if n > 2 * fade:
        wave[:fade] *= np.linspace(0, 1, fade)
        wave[-fade:] *= np.linspace(1, 0, fade)
    return (wave * 32767).astype(np.int16)


class Earcons:
    """Short synthesized tones that audibly mark state transitions.

    Plays *blocking* so callers can confidently mute the mic for the duration
    of the beep — otherwise the speaker output leaks into the mic and the
    wake-word model false-fires in a feedback loop.
    """

    def __init__(self, sample_rate: int = 22050, device: str | int | None = None) -> None:
        self.sample_rate = sample_rate
        self.device = device
        self._wake = _tone(880, 90, sample_rate)
        self._done = _tone(660, 70, sample_rate)
        self._error = _tone(220, 180, sample_rate)

    def _play_blocking(self, samples: np.ndarray) -> None:
        try:
            sd.play(samples, self.sample_rate, device=self.device, blocking=True)
        except Exception as exc:
            log.warning("earcon playback failed: %s", exc)

    async def _play(self, samples: np.ndarray) -> None:
        await asyncio.to_thread(self._play_blocking, samples)

    async def wake(self) -> None:
        await self._play(self._wake)

    async def done(self) -> None:
        await self._play(self._done)

    async def error(self) -> None:
        await self._play(self._error)


async def play_pcm(pcm: np.ndarray, sample_rate: int, device: str | int | None = None) -> None:
    """Play int16 PCM and block until finished (run off the event loop).

    Capped at audio-length + 10 s so a wedged PipeWire client can't hang the
    whole assistant. We can't actually kill the worker thread, but the
    coroutine returns and the pipeline recovers."""

    def _blocking() -> None:
        sd.play(pcm, sample_rate, device=device, blocking=True)

    expected_seconds = max(1.0, pcm.size / float(sample_rate))
    try:
        await asyncio.wait_for(
            asyncio.to_thread(_blocking),
            timeout=expected_seconds + 10.0,
        )
    except asyncio.TimeoutError:
        log.error("audio playback exceeded expected duration; abandoning")
        try:
            sd.stop()
        except Exception:
            pass
