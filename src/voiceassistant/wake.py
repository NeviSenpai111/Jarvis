from __future__ import annotations

import logging
import time

import numpy as np

log = logging.getLogger(__name__)


class WakeDetector:
    """openWakeWord wrapper.

    Feed one PCM frame at a time via `feed()`; it returns True when the wake
    phrase is detected (with cooldown applied to suppress duplicate fires).
    """

    CHUNK = 1280  # 80 ms @ 16 kHz, what openWakeWord prefers

    def __init__(
        self,
        phrase: str,
        threshold: float = 0.5,
        cooldown_seconds: float = 1.0,
    ) -> None:
        from openwakeword.model import Model

        self.phrase = phrase
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self.model = Model(wakeword_models=[phrase], inference_framework="onnx")
        self._last_fire = 0.0
        self._buf = np.zeros(0, dtype=np.int16)

    def feed(self, frame: np.ndarray) -> bool:
        """Push a frame; returns True if a wake event fires (post-cooldown)."""
        self._buf = np.concatenate([self._buf, frame])
        fired = False
        while len(self._buf) >= self.CHUNK:
            chunk = self._buf[: self.CHUNK]
            self._buf = self._buf[self.CHUNK :]
            scores = self.model.predict(chunk)
            for name, score in scores.items():
                if score >= self.threshold:
                    log.info("wake fired: %s (%.2f)", name, score)
                    fired = True
        if not fired:
            return False
        now = time.monotonic()
        if now - self._last_fire < self.cooldown_seconds:
            return False
        self._last_fire = now
        return True

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.int16)
        try:
            self.model.reset()
        except AttributeError:
            pass
