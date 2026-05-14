from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from voiceassistant.actions.media import MediaControl


@pytest.fixture
def fake_playerctl(monkeypatch):
    """Patch shutil.which and subprocess exec so we can assert the call
    without touching the system."""
    monkeypatch.setattr("voiceassistant.actions.media.shutil.which", lambda _: "/usr/bin/playerctl")

    captured: dict = {"args": None, "rc": 0, "stderr": b""}

    class _FakeProc:
        def __init__(self) -> None:
            self.returncode = captured["rc"]

        async def communicate(self):
            return b"", captured["stderr"]

    async def _fake_exec(*args, **kwargs):
        captured["args"] = args
        return _FakeProc()

    monkeypatch.setattr(
        "voiceassistant.actions.media.asyncio.create_subprocess_exec",
        _fake_exec,
    )
    return captured


async def test_pause(ctx, fake_playerctl):
    response = await MediaControl().execute({"action": "pause"}, ctx)
    assert response.ok is True
    assert fake_playerctl["args"][:2] == ("playerctl", "pause")


async def test_skip_aliases_to_next(ctx, fake_playerctl):
    response = await MediaControl().execute({"action": "skip"}, ctx)
    assert response.ok is True
    assert fake_playerctl["args"][:2] == ("playerctl", "next")


async def test_play_pause(ctx, fake_playerctl):
    response = await MediaControl().execute({"action": "play_pause"}, ctx)
    assert response.ok is True
    assert fake_playerctl["args"][:2] == ("playerctl", "play-pause")


async def test_unknown_action(ctx, fake_playerctl):
    response = await MediaControl().execute({"action": "explode"}, ctx)
    assert response.ok is False


async def test_no_players(ctx, fake_playerctl):
    fake_playerctl["rc"] = 1
    fake_playerctl["stderr"] = b"No players found"
    response = await MediaControl().execute({"action": "play"}, ctx)
    assert response.ok is False
    assert "playing" in response.text.lower()


async def test_missing_binary(ctx, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.media.shutil.which", lambda _: None)
    response = await MediaControl().execute({"action": "play"}, ctx)
    assert response.ok is False


_ = AsyncMock
