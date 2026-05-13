from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.yaml"
USER_CONFIG_PATH = Path.home() / ".config" / "voiceassistant" / "config.yaml"


class WakeConfig(BaseModel):
    phrase: str = "hey_jarvis"
    threshold: float = 0.5
    cooldown_seconds: float = 1.0


class STTConfig(BaseModel):
    model: str = "base.en"
    device: str = "cuda"
    compute_type: str = "float16"
    language: str = "en"


class NLUConfig(BaseModel):
    ollama_host: str = "http://localhost:11434"
    model: str = "qwen2.5:3b-instruct"
    timeout_seconds: float = 15.0


class TTSConfig(BaseModel):
    voice_model: str = "en_US-amy-medium"
    speed: float = 1.0
    enabled: bool = True


class AudioConfig(BaseModel):
    sample_rate: int = 16000
    frame_ms: int = 80
    input_device: str | int | None = None
    output_device: str | int | None = None
    max_utterance_seconds: float = 12.0
    end_silence_ms: int = 700


class ActionsConfig(BaseModel):
    notes_path: Path = Field(default_factory=lambda: Path.home() / "notes" / "voice.md")
    allow_shell: bool = False
    shell_allowlist: list[str] = Field(default_factory=list)
    app_aliases: dict[str, str] = Field(default_factory=dict)


class StorageConfig(BaseModel):
    db_path: Path = Field(
        default_factory=lambda: Path.home() / ".local" / "share" / "voiceassistant" / "state.db"
    )


class LoggingConfig(BaseModel):
    level: str = "INFO"


class Config(BaseModel):
    wake: WakeConfig = Field(default_factory=WakeConfig)
    stt: STTConfig = Field(default_factory=STTConfig)
    nlu: NLUConfig = Field(default_factory=NLUConfig)
    tts: TTSConfig = Field(default_factory=TTSConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    actions: ActionsConfig = Field(default_factory=ActionsConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    @property
    def models_dir(self) -> Path:
        return PROJECT_ROOT / "models"


def _expand(value):
    if isinstance(value, str):
        return os.path.expandvars(os.path.expanduser(value))
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return _expand(data)


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: Path | None = None) -> Config:
    default = _read_yaml(DEFAULT_CONFIG_PATH)
    user = _read_yaml(path) if path else _read_yaml(USER_CONFIG_PATH)
    merged = _deep_merge(default, user)
    return Config.model_validate(merged)
