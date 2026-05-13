from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from voiceassistant.actions.base import ActionContext
from voiceassistant.config import (
    ActionsConfig,
    AudioConfig,
    Config,
    LoggingConfig,
    NLUConfig,
    STTConfig,
    StorageConfig,
    TTSConfig,
    WakeConfig,
)
from voiceassistant.storage import Storage


@pytest.fixture
def tmp_config(tmp_path: Path) -> Config:
    return Config(
        wake=WakeConfig(),
        stt=STTConfig(device="cpu", compute_type="int8"),
        nlu=NLUConfig(),
        tts=TTSConfig(enabled=False),
        audio=AudioConfig(),
        actions=ActionsConfig(
            notes_path=tmp_path / "voice.md",
            allow_shell=False,
            shell_allowlist=[],
            app_aliases={"firefox": "firefox", "editor": "code"},
        ),
        storage=StorageConfig(db_path=tmp_path / "state.db"),
        logging=LoggingConfig(level="WARNING"),
    )


@pytest.fixture
async def open_storage(tmp_config: Config) -> Storage:
    storage = Storage(tmp_config.storage.db_path)
    await storage.open()
    try:
        yield storage
    finally:
        await storage.close()


@pytest.fixture
async def ctx(tmp_config: Config, open_storage: Storage) -> ActionContext:
    return ActionContext(config=tmp_config, storage=open_storage)


class FakeOllamaClient:
    """In-memory stand-in for ollama.AsyncClient.chat()."""

    def __init__(self, responses: dict[str, dict[str, Any]] | None = None) -> None:
        self.responses = responses or {}
        self.calls: list[str] = []
        self.fail = False

    async def chat(self, *, model: str, messages: list[dict], format: str, options: dict | None = None):
        if self.fail:
            raise RuntimeError("ollama down")
        utterance = messages[-1]["content"]
        self.calls.append(utterance)
        # Caller can register exact match keys, or a default under "*".
        import json

        payload = self.responses.get(utterance, self.responses.get("*", {"intent": "unknown", "slots": {}, "spoken_reply": ""}))
        return {"message": {"content": json.dumps(payload)}}


@pytest.fixture
def fake_ollama() -> FakeOllamaClient:
    return FakeOllamaClient()


# Ensure asyncio mode picks up async fixtures.
@pytest.fixture
def anyio_backend():
    return "asyncio"


_ = asyncio  # silence unused-import lint
