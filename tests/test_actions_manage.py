from __future__ import annotations

from datetime import datetime, timedelta

from freezegun import freeze_time

from voiceassistant.actions.manage import ManageScheduled
from voiceassistant.actions.reminder import SetReminder
from voiceassistant.actions.timer import SetTimer


async def _seed_two_timers_and_one_reminder(ctx):
    with freeze_time("2026-05-14 12:00:00"):
        await SetTimer().execute({"duration_seconds": 600}, ctx)
        await SetTimer().execute({"duration_seconds": 1800}, ctx)
        await SetReminder().execute(
            {"when": "2026-05-14T15:00:00", "text": "call dad"}, ctx
        )


async def test_list_all(ctx):
    await _seed_two_timers_and_one_reminder(ctx)
    with freeze_time("2026-05-14 12:00:00"):
        response = await ManageScheduled().execute({"operation": "list"}, ctx)
    assert response.ok is True
    # 2 timers + 1 reminder = 3 items in the spoken reply.
    assert response.text.count(";") == 2
    assert "call dad" in response.text


async def test_list_filtered_by_kind(ctx):
    await _seed_two_timers_and_one_reminder(ctx)
    with freeze_time("2026-05-14 12:00:00"):
        response = await ManageScheduled().execute(
            {"operation": "list", "kind": "reminder"}, ctx
        )
    assert "call dad" in response.text
    assert "timer" not in response.text.lower()


async def test_time_left_uses_next_to_fire(ctx):
    await _seed_two_timers_and_one_reminder(ctx)
    with freeze_time("2026-05-14 12:00:00"):
        response = await ManageScheduled().execute(
            {"operation": "time_left", "kind": "timer"}, ctx
        )
    assert response.ok is True
    assert "10 minutes" in response.text


async def test_cancel_latest_removes_one(ctx):
    await _seed_two_timers_and_one_reminder(ctx)
    response = await ManageScheduled().execute(
        {"operation": "cancel", "kind": "timer"}, ctx
    )
    assert response.ok is True
    remaining = await ctx.storage.list_pending("timer")
    assert len(remaining) == 1


async def test_cancel_all(ctx):
    await _seed_two_timers_and_one_reminder(ctx)
    response = await ManageScheduled().execute({"operation": "cancel_all"}, ctx)
    assert response.ok is True
    remaining = await ctx.storage.list_pending()
    assert remaining == []


async def test_cancel_when_nothing_pending(ctx):
    response = await ManageScheduled().execute({"operation": "cancel"}, ctx)
    assert response.ok is False


async def test_unknown_operation(ctx):
    response = await ManageScheduled().execute({"operation": "explode"}, ctx)
    assert response.ok is False


_ = timedelta
_ = datetime
