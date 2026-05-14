"""Tests for the second batch of new actions: SuspendSystem, Screenshot, ReadNote."""
from __future__ import annotations

from pathlib import Path

import pytest

from voiceassistant.actions.notes import ReadNote, TakeNote
from voiceassistant.actions.system import Screenshot, SuspendSystem


# ---- SuspendSystem ----------------------------------------------------------


@pytest.fixture
def fake_spawn(monkeypatch):
    calls: list[list[str]] = []

    async def _fake_spawn(args):
        calls.append(args)
        return 12345

    monkeypatch.setattr("voiceassistant.actions.system._spawn_detached", _fake_spawn)
    return calls


async def test_suspend_runs_systemctl(ctx, fake_spawn, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda _: "/usr/bin/systemctl")
    response = await SuspendSystem().execute({}, ctx)
    assert response.ok is True
    assert fake_spawn == [["systemctl", "suspend"]]


async def test_suspend_missing_systemctl(ctx, fake_spawn, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda _: None)
    response = await SuspendSystem().execute({}, ctx)
    assert response.ok is False
    assert fake_spawn == []


# ---- Screenshot -------------------------------------------------------------


@pytest.fixture
def fake_run(monkeypatch):
    calls: list[list[str]] = []
    result = {"rc": 0, "out": ""}

    async def _fake_run(args):
        calls.append(args)
        return result["rc"], result["out"]

    monkeypatch.setattr("voiceassistant.actions.system._run", _fake_run)
    return calls, result


async def test_screenshot_prefers_grim(ctx, fake_run, monkeypatch, tmp_path: Path):
    # grim present → grim wins.
    monkeypatch.setattr(
        "voiceassistant.actions.system.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == "grim" else None,
    )
    monkeypatch.setattr("voiceassistant.actions.system._pictures_dir", lambda: tmp_path)
    calls, _ = fake_run
    response = await Screenshot().execute({}, ctx)
    assert response.ok is True
    assert calls[0][0] == "grim"
    assert calls[0][1].startswith(str(tmp_path))


async def test_screenshot_falls_back_to_maim(ctx, fake_run, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        "voiceassistant.actions.system.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == "maim" else None,
    )
    monkeypatch.setattr("voiceassistant.actions.system._pictures_dir", lambda: tmp_path)
    calls, _ = fake_run
    response = await Screenshot().execute({}, ctx)
    assert response.ok is True
    assert calls[0][0] == "maim"


async def test_screenshot_no_tool_installed(ctx, fake_run, monkeypatch, tmp_path: Path):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda _: None)
    monkeypatch.setattr("voiceassistant.actions.system._pictures_dir", lambda: tmp_path)
    response = await Screenshot().execute({}, ctx)
    assert response.ok is False


async def test_screenshot_capture_failure(ctx, fake_run, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        "voiceassistant.actions.system.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == "grim" else None,
    )
    monkeypatch.setattr("voiceassistant.actions.system._pictures_dir", lambda: tmp_path)
    _, result = fake_run
    result["rc"] = 1
    response = await Screenshot().execute({}, ctx)
    assert response.ok is False


# ---- ReadNote ---------------------------------------------------------------


async def test_read_note_no_file(ctx):
    response = await ReadNote().execute({}, ctx)
    assert response.ok is False


async def test_read_last_note(ctx):
    await TakeNote().execute({"text": "first note"}, ctx)
    await TakeNote().execute({"text": "second note"}, ctx)
    response = await ReadNote().execute({}, ctx)
    assert response.ok is True
    # Default count=1 → only the most recent.
    assert "second note" in response.text
    assert "first note" not in response.text


async def test_read_multiple(ctx):
    for i in range(3):
        await TakeNote().execute({"text": f"note {i}"}, ctx)
    response = await ReadNote().execute({"count": 3}, ctx)
    assert "note 0" in response.text
    assert "note 1" in response.text
    assert "note 2" in response.text


async def test_read_caps_at_five(ctx):
    for i in range(10):
        await TakeNote().execute({"text": f"note {i}"}, ctx)
    response = await ReadNote().execute({"count": 999}, ctx)
    # Only the last 5 of the 10 should appear (notes 5..9).
    assert "note 9" in response.text
    assert "note 5" in response.text
    assert "note 4" not in response.text


async def test_read_strips_timestamp_prefix(ctx):
    await TakeNote().execute({"text": "buy bread"}, ctx)
    response = await ReadNote().execute({}, ctx)
    # No leading "- 2026-..." in the spoken reply.
    assert "- 2" not in response.text
    assert "buy bread" in response.text
