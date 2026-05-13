from __future__ import annotations

from datetime import datetime, timedelta

from voiceassistant.scheduler import Scheduler
from voiceassistant.storage import ScheduledItem


async def test_scheduler_fires_due_items_only(open_storage):
    now = datetime(2026, 5, 13, 12, 0, 0)
    await open_storage.add_scheduled("timer", None, now - timedelta(seconds=1))
    await open_storage.add_scheduled("reminder", "later", now + timedelta(minutes=10))

    fired: list[ScheduledItem] = []

    async def on_fire(item: ScheduledItem) -> None:
        fired.append(item)

    sched = Scheduler(open_storage, on_fire=on_fire, now_fn=lambda: now)
    await sched.tick()
    assert [f.kind for f in fired] == ["timer"]

    # Second tick should not refire the same item.
    await sched.tick()
    assert len(fired) == 1


async def test_scheduler_swallows_handler_errors(open_storage):
    now = datetime(2026, 5, 13, 12, 0, 0)
    await open_storage.add_scheduled("timer", None, now - timedelta(seconds=1))

    async def on_fire(item: ScheduledItem) -> None:
        raise RuntimeError("boom")

    sched = Scheduler(open_storage, on_fire=on_fire, now_fn=lambda: now)
    # Should not raise.
    await sched.tick()
