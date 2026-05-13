from __future__ import annotations

from datetime import datetime, timedelta

from freezegun import freeze_time

from voiceassistant.actions.notes import TakeNote
from voiceassistant.actions.reminder import SetReminder
from voiceassistant.actions.timer import SetTimer


async def test_timer_inserts_row(ctx):
    handler = SetTimer()
    with freeze_time("2026-05-13 12:00:00"):
        response = await handler.execute({"duration_seconds": 600}, ctx)
    assert response.ok is True
    items = await ctx.storage.due_items(datetime(2026, 5, 13, 12, 10, 0))
    assert len(items) == 1
    assert items[0].kind == "timer"


async def test_timer_rejects_negative(ctx):
    response = await SetTimer().execute({"duration_seconds": 0}, ctx)
    assert response.ok is False


async def test_timer_rejects_too_long(ctx):
    response = await SetTimer().execute({"duration_seconds": 25 * 3600}, ctx)
    assert response.ok is False


async def test_timer_rejects_garbage(ctx):
    response = await SetTimer().execute({"duration_seconds": "ten"}, ctx)
    assert response.ok is False


async def test_reminder_past_rejected(ctx):
    with freeze_time("2026-05-13 12:00:00"):
        response = await SetReminder().execute(
            {"when": "2026-05-13T11:00:00", "text": "call mom"}, ctx
        )
    assert response.ok is False


async def test_reminder_future_inserted(ctx):
    with freeze_time("2026-05-13 12:00:00"):
        response = await SetReminder().execute(
            {"when": "2026-05-13T15:00:00", "text": "call mom"}, ctx
        )
    assert response.ok is True
    items = await ctx.storage.due_items(datetime(2026, 5, 13, 15, 0, 1))
    assert items[0].text == "call mom"


async def test_reminder_missing_fields(ctx):
    assert not (await SetReminder().execute({"when": "2026-05-13T15:00:00"}, ctx)).ok
    assert not (await SetReminder().execute({"text": "x"}, ctx)).ok


async def test_take_note_appends(ctx):
    response = await TakeNote().execute({"text": "buy groceries"}, ctx)
    assert response.ok is True
    contents = ctx.config.actions.notes_path.read_text()
    assert "buy groceries" in contents


async def test_take_note_rejects_empty(ctx):
    response = await TakeNote().execute({"text": "   "}, ctx)
    assert response.ok is False
    assert not ctx.config.actions.notes_path.exists()


# Silence unused-import lint:
_ = timedelta
