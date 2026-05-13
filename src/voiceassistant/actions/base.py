from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from voiceassistant.config import Config
from voiceassistant.storage import Storage


@dataclass(slots=True)
class Response:
    text: str
    ok: bool = True


@dataclass(slots=True)
class ActionContext:
    config: Config
    storage: Storage


class ActionHandler(Protocol):
    async def execute(self, slots: dict, ctx: ActionContext) -> Response: ...
