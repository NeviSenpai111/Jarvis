from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from voiceassistant.storage import ScheduledItem, Storage

log = logging.getLogger(__name__)


class Scheduler:
    """Polls the storage for due timers/reminders once per second."""

    def __init__(
        self,
        storage: Storage,
        on_fire: Callable[[ScheduledItem], Awaitable[None]],
        poll_seconds: float = 1.0,
        now_fn: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.storage = storage
        self.on_fire = on_fire
        self.poll_seconds = poll_seconds
        self._now = now_fn

    async def run(self) -> None:
        log.info("scheduler running (poll=%ss)", self.poll_seconds)
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("scheduler tick error: %s", exc)
            await asyncio.sleep(self.poll_seconds)

    async def tick(self) -> None:
        now = self._now()
        due = await self.storage.due_items(now)
        for item in due:
            await self.storage.mark_fired(item.id, now)
            try:
                await self.on_fire(item)
            except Exception as exc:
                log.exception("scheduled-item handler raised for %s: %s", item.id, exc)
