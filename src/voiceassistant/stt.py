from __future__ import annotations

import asyncio
import logging

import numpy as np

log = logging.getLogger(__name__)


class Transcriber:
    """faster-whisper wrapper. Heavy model load happens once in `load()`."""

    def __init__(
        self,
        model: str = "base.en",
        device: str = "cuda",
        compute_type: str = "float16",
        language: str = "en",
    ) -> None:
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._model = None

    def load(self) -> None:
        from faster_whisper import WhisperModel

        log.info("loading whisper model %s on %s (%s)", self.model_name, self.device, self.compute_type)
        self._model = WhisperModel(
            self.model_name,
            device=self.device,
            compute_type=self.compute_type,
        )

    def _transcribe(self, pcm_int16: np.ndarray, sample_rate: int) -> str:
        if self._model is None:
            raise RuntimeError("Transcriber not loaded")
        audio = pcm_int16.astype(np.float32) / 32768.0
        # faster-whisper resamples internally if needed, but 16k is native.
        segments, _info = self._model.transcribe(
            audio,
            language=self.language,
            beam_size=1,
            vad_filter=False,
        )
        return " ".join(s.text.strip() for s in segments).strip()

    async def transcribe(self, pcm_int16: np.ndarray, sample_rate: int) -> str:
        if pcm_int16.size == 0:
            return ""
        return await asyncio.to_thread(self._transcribe, pcm_int16, sample_rate)
