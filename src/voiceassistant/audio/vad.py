from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)


class SileroVAD:
    """Wraps the silero-vad ONNX model.

    silero-vad expects 16 kHz float32 in 512-sample chunks. We re-chunk the
    incoming PCM frames internally.
    """

    SAMPLE_RATE = 16000
    CHUNK = 512

    def __init__(self, threshold: float = 0.5) -> None:
        from silero_vad import load_silero_vad

        self.model = load_silero_vad(onnx=True)
        self.threshold = threshold
        self._buf = np.zeros(0, dtype=np.float32)

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float32)
        try:
            self.model.reset_states()
        except AttributeError:
            pass

    def is_speech(self, pcm_int16: np.ndarray) -> bool:
        """Returns True if any 512-sample chunk in the input crosses threshold."""
        import torch

        audio = pcm_int16.astype(np.float32) / 32768.0
        self._buf = np.concatenate([self._buf, audio])
        spoke = False
        while len(self._buf) >= self.CHUNK:
            chunk = self._buf[: self.CHUNK]
            self._buf = self._buf[self.CHUNK :]
            prob = float(self.model(torch.from_numpy(chunk), self.SAMPLE_RATE).item())
            if prob >= self.threshold:
                spoke = True
        return spoke


class UtteranceCollector:
    """Accumulates frames during LISTENING until VAD signals end-of-speech.

    Call `feed(frame)` for each captured frame. When `done` becomes True, the
    utterance is ready: read `pcm`.
    """

    def __init__(
        self,
        vad: SileroVAD,
        sample_rate: int,
        max_seconds: float,
        end_silence_ms: int,
        no_speech_timeout_ms: int = 2000,
    ) -> None:
        self.vad = vad
        self.sample_rate = sample_rate
        self.max_seconds = max_seconds
        self.end_silence_ms = end_silence_ms
        self.no_speech_timeout_ms = no_speech_timeout_ms
        self.reset()

    def reset(self) -> None:
        self.vad.reset()
        self._frames: list[np.ndarray] = []
        self._silence_ms = 0
        self._elapsed_ms = 0
        self._saw_speech = False
        self.done = False

    def feed(self, frame: np.ndarray) -> None:
        if self.done:
            return
        self._frames.append(frame)
        frame_ms = int(round(len(frame) * 1000 / self.sample_rate))
        self._elapsed_ms += frame_ms

        if self.vad.is_speech(frame):
            self._saw_speech = True
            self._silence_ms = 0
        elif self._saw_speech:
            self._silence_ms += frame_ms

        if self._saw_speech and self._silence_ms >= self.end_silence_ms:
            self.done = True
        elif self._elapsed_ms >= self.max_seconds * 1000:
            self.done = True
        elif not self._saw_speech and self._elapsed_ms >= self.no_speech_timeout_ms:
            self.done = True

    @property
    def pcm(self) -> np.ndarray:
        if not self._frames:
            return np.zeros(0, dtype=np.int16)
        return np.concatenate(self._frames)

    @property
    def saw_speech(self) -> bool:
        return self._saw_speech
