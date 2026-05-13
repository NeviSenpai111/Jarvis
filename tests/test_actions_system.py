from __future__ import annotations

import pytest

from voiceassistant.actions.system import (
    LaunchApp,
    LockScreen,
    OpenUrl,
    RunShell,
    SetBrightness,
    SetVolume,
)


@pytest.fixture
def fake_spawn(monkeypatch):
    calls: list[list[str]] = []

    async def _fake_spawn(args):
        calls.append(args)
        return 12345

    monkeypatch.setattr("voiceassistant.actions.system._spawn_detached", _fake_spawn)
    return calls


@pytest.fixture
def fake_run(monkeypatch):
    calls: list[list[str]] = []
    result = {"rc": 0, "out": ""}

    async def _fake_run(args):
        calls.append(args)
        return result["rc"], result["out"]

    monkeypatch.setattr("voiceassistant.actions.system._run", _fake_run)
    return calls, result


async def test_launch_app_known_alias(ctx, fake_spawn, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda _: "/usr/bin/firefox")
    response = await LaunchApp().execute({"app": "firefox"}, ctx)
    assert response.ok is True
    assert fake_spawn == [["firefox"]]


async def test_launch_app_unknown_alias(ctx, fake_spawn):
    response = await LaunchApp().execute({"app": "nopesoft"}, ctx)
    assert response.ok is False
    assert fake_spawn == []


async def test_launch_app_missing_binary(ctx, fake_spawn, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda _: None)
    response = await LaunchApp().execute({"app": "firefox"}, ctx)
    assert response.ok is False


async def test_set_volume_calls_wpctl(ctx, fake_run, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda name: f"/usr/bin/{name}")
    calls, _ = fake_run
    response = await SetVolume().execute({"percent": 30}, ctx)
    assert response.ok is True
    assert calls[0] == ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.30"]


async def test_set_volume_clamps(ctx, fake_run, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda name: f"/usr/bin/{name}")
    calls, _ = fake_run
    await SetVolume().execute({"percent": 9999}, ctx)
    assert calls[0][-1] == "1.00"


async def test_set_brightness_calls_brightnessctl(ctx, fake_run, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda name: f"/usr/bin/{name}")
    calls, _ = fake_run
    response = await SetBrightness().execute({"percent": 50}, ctx)
    assert response.ok is True
    assert calls[0] == ["brightnessctl", "set", "50%"]


async def test_lock_screen_calls_loginctl(ctx, fake_run, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.shutil.which", lambda name: f"/usr/bin/{name}")
    calls, _ = fake_run
    response = await LockScreen().execute({}, ctx)
    assert response.ok is True
    assert calls[0] == ["loginctl", "lock-session"]


async def test_open_url_prepends_https(ctx, fake_spawn):
    response = await OpenUrl().execute({"url": "github.com"}, ctx)
    assert response.ok is True
    assert fake_spawn == [["xdg-open", "https://github.com"]]


async def test_open_url_rejects_bad_scheme(ctx, fake_spawn):
    response = await OpenUrl().execute({"url": "file:///etc/passwd"}, ctx)
    assert response.ok is False
    assert fake_spawn == []


async def test_run_shell_disabled_by_default(ctx, fake_run):
    response = await RunShell().execute({"command": "ls"}, ctx)
    assert response.ok is False


async def test_run_shell_blocked_when_not_allowlisted(ctx, fake_run):
    ctx.config.actions.allow_shell = True
    ctx.config.actions.shell_allowlist = ["ls"]
    response = await RunShell().execute({"command": "rm -rf /"}, ctx)
    assert response.ok is False


async def test_run_shell_runs_allowlisted(ctx, fake_run, monkeypatch):
    ctx.config.actions.allow_shell = True
    ctx.config.actions.shell_allowlist = ["echo"]
    response = await RunShell().execute({"command": "echo hi"}, ctx)
    assert response.ok is True
