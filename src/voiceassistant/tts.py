from __future__ import annotations

import asyncio
import json
import logging
import shutil
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


def _find_piper_binary() -> str | None:
    """Arch's piper-tts-git ships /usr/bin/piper-tts; upstream tarballs
    install as 'piper'. Probe both."""
    for name in ("piper-tts", "piper"):
        path = shutil.which(name)
        if path:
            return path
    return None

# Piper streams 22050 Hz int16 mono PCM on stdout by default; the actual rate
# is in the voice's .onnx.json sidecar.


class PiperTTS:
    """Synthesizes speech with the `piper` binary.

    The binary reads text on stdin and writes raw PCM to stdout. We launch
    one subprocess per utterance — keeps the model loaded only when needed.
    """

    def __init__(self, voice_model: str, models_dir: Path, speed: float = 1.0) -> None:
        self.voice_path = (models_dir / "piper" / f"{voice_model}.onnx").resolve()
        self.config_path = self.voice_path.with_suffix(".onnx.json")
        self.speed = speed
        self.sample_rate = self._read_sample_rate()
        self.binary = _find_piper_binary()
        if self.binary is None:
            log.warning("piper binary not found on PATH; TTS will be silent")

    def _read_sample_rate(self) -> int:
        if not self.config_path.exists():
            log.warning("piper voice config missing: %s; assuming 22050 Hz", self.config_path)
            return 22050
        with self.config_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return int(data.get("audio", {}).get("sample_rate", 22050))

    async def synthesize(self, text: str) -> np.ndarray:
        if not text.strip():
            return np.zeros(0, dtype=np.int16)
        if self.binary is None:
            return np.zeros(0, dtype=np.int16)
        if not self.voice_path.exists():
            log.error("piper voice model not found: %s", self.voice_path)
            return np.zeros(0, dtype=np.int16)
        args = [
            self.binary,
            "--model",
            str(self.voice_path),
            "--output-raw",
            "--length_scale",
            str(1.0 / self.speed),
        ]
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(text.encode("utf-8")),
                timeout=20.0,
            )
        except asyncio.TimeoutError:
            log.error("piper timed out synthesizing %d chars", len(text))
            proc.kill()
            await proc.wait()
            return np.zeros(0, dtype=np.int16)
        if proc.returncode != 0:
            log.error("piper failed (rc=%d): %s", proc.returncode, stderr.decode(errors="ignore"))
            return np.zeros(0, dtype=np.int16)
        return np.frombuffer(stdout, dtype=np.int16)
