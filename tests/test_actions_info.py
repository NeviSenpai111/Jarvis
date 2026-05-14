from __future__ import annotations

from datetime import datetime

from voiceassistant.actions.info import GetDate, GetTime


async def test_get_time(ctx, monkeypatch):
    monkeypatch.setattr(
        "voiceassistant.actions.info._now",
        lambda: datetime(2026, 5, 14, 15, 42),
    )
    response = await GetTime().execute({}, ctx)
    assert response.ok is True
    assert "3:42" in response.text
    assert "pm" in response.text.lower()


async def test_get_date(ctx, monkeypatch):
    monkeypatch.setattr(
        "voiceassistant.actions.info._now",
        lambda: datetime(2026, 5, 14, 15, 42),
    )
    response = await GetDate().execute({}, ctx)
    assert response.ok is True
    assert "Thursday" in response.text
    assert "May" in response.text
