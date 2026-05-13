from __future__ import annotations

import asyncio
import logging
from enum import Enum

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"


class StateMachine:
    """Single-source-of-truth for pipeline state.

    The wake detector is paused unless we are in IDLE — this prevents the
    assistant from waking itself up while it is speaking.
    """

    def __init__(self) -> None:
        self._state = State.IDLE
        self._lock = asyncio.Lock()
        self._changed = asyncio.Event()

    @property
    def state(self) -> State:
        return self._state

    @property
    def is_idle(self) -> bool:
        return self._state == State.IDLE

    async def transition(self, new: State) -> None:
        async with self._lock:
            if new == self._state:
                return
            log.debug("state: %s -> %s", self._state.value, new.value)
            self._state = new
            self._changed.set()
            self._changed.clear()
