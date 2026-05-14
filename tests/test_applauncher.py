from __future__ import annotations

from pathlib import Path

import pytest

from voiceassistant.actions import applauncher
from voiceassistant.actions.applauncher import find_app
from voiceassistant.actions.system import LaunchApp


def _write_desktop(path: Path, name: str, exec_line: str, **extra: str) -> None:
    body = ["[Desktop Entry]", "Type=Application", f"Name={name}", f"Exec={exec_line}"]
    for k, v in extra.items():
        body.append(f"{k}={v}")
    path.write_text("\n".join(body) + "\n", encoding="utf-8")


@pytest.fixture
def desktop_dir(tmp_path, monkeypatch):
    """Isolate the .desktop scan to a tmp dir so the test doesn't depend on
    what's installed on the developer's machine."""
    apps = tmp_path / "applications"
    apps.mkdir()
    monkeypatch.setattr(applauncher, "_desktop_dirs", lambda: [apps])
    monkeypatch.setattr(applauncher.shutil, "which", lambda _: None)
    return apps


def test_finds_binary_on_path(monkeypatch):
    monkeypatch.setattr(applauncher.shutil, "which", lambda n: "/usr/bin/steam" if n == "steam" else None)
    assert find_app("steam") == ["steam"]


def test_finds_by_filename_stem(desktop_dir):
    _write_desktop(desktop_dir / "steam.desktop", "Steam", "/usr/bin/steam %U")
    assert find_app("steam") == ["/usr/bin/steam"]


def test_finds_flatpak_reverse_dns(desktop_dir):
    _write_desktop(
        desktop_dir / "com.discordapp.Discord.desktop",
        "Discord",
        "/usr/bin/flatpak run --branch=stable com.discordapp.Discord",
    )
    assert find_app("discord") == [
        "/usr/bin/flatpak",
        "run",
        "--branch=stable",
        "com.discordapp.Discord",
    ]


def test_strips_field_codes(desktop_dir):
    _write_desktop(desktop_dir / "gedit.desktop", "Text Editor", "gedit %U %i %c")
    assert find_app("gedit") == ["gedit"]


def test_matches_by_display_name(desktop_dir):
    # "Visual Studio Code" has binary name "code" — the user says "code"
    # OR the full name.
    _write_desktop(desktop_dir / "code.desktop", "Visual Studio Code", "/usr/bin/code %F")
    assert find_app("code") == ["/usr/bin/code"]
    assert find_app("visual studio code") == ["/usr/bin/code"]


def test_skips_nodisplay(desktop_dir):
    _write_desktop(
        desktop_dir / "secret.desktop",
        "Secret",
        "/usr/bin/secret",
        NoDisplay="true",
    )
    assert find_app("secret") is None


def test_returns_none_when_nothing_matches(desktop_dir):
    _write_desktop(desktop_dir / "firefox.desktop", "Firefox", "firefox %U")
    assert find_app("blender") is None


def test_exact_filename_wins_over_substring(desktop_dir):
    _write_desktop(desktop_dir / "steam.desktop", "Steam", "/usr/bin/steam")
    _write_desktop(desktop_dir / "steam-runtime.desktop", "Steam Runtime", "/usr/bin/steam-runtime")
    assert find_app("steam") == ["/usr/bin/steam"]


# ---- LaunchApp integration --------------------------------------------------


@pytest.fixture
def fake_spawn(monkeypatch):
    calls: list[list[str]] = []

    async def _fake_spawn(args):
        calls.append(args)
        return 12345

    monkeypatch.setattr("voiceassistant.actions.system._spawn_detached", _fake_spawn)
    return calls


async def test_launch_app_falls_back_to_find_app(ctx, fake_spawn, monkeypatch):
    """If the app isn't in actions.app_aliases, LaunchApp should use find_app."""
    monkeypatch.setattr(
        "voiceassistant.actions.system.find_app",
        lambda name: ["/usr/bin/steam"] if name == "steam" else None,
    )
    response = await LaunchApp().execute({"app": "steam"}, ctx)
    assert response.ok is True
    assert fake_spawn == [["/usr/bin/steam"]]


async def test_launch_app_unknown_app(ctx, fake_spawn, monkeypatch):
    monkeypatch.setattr("voiceassistant.actions.system.find_app", lambda _: None)
    response = await LaunchApp().execute({"app": "nopesoft"}, ctx)
    assert response.ok is False
    assert fake_spawn == []


async def test_alias_still_wins_over_find_app(ctx, fake_spawn, monkeypatch):
    """A configured alias must not be overridden by a .desktop match."""
    called: dict = {"find_app": False}

    def _fake_find_app(_):
        called["find_app"] = True
        return ["/usr/bin/some-other-binary"]

    monkeypatch.setattr("voiceassistant.actions.system.find_app", _fake_find_app)
    monkeypatch.setattr(
        "voiceassistant.actions.system.shutil.which",
        lambda _: "/usr/bin/firefox",
    )
    response = await LaunchApp().execute({"app": "firefox"}, ctx)
    assert response.ok is True
    assert fake_spawn == [["firefox"]]
    assert called["find_app"] is False
