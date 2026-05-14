from __future__ import annotations

import asyncio
import logging
import os
import shlex
import shutil
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from voiceassistant.actions.applauncher import find_app
from voiceassistant.actions.base import ActionContext, Response

log = logging.getLogger(__name__)


# Session-scoped env vars that GUI apps need to find the display server and
# bus. systemd-run --user doesn't always inherit them (depends on whether the
# user manager imported them on session start), so we forward explicitly.
_FORWARD_ENV = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "XDG_RUNTIME_DIR",
    "XDG_SESSION_TYPE",
    "XDG_CURRENT_DESKTOP",
    "DBUS_SESSION_BUS_ADDRESS",
    "PULSE_SERVER",
    "XDG_DATA_DIRS",
    "PATH",
)


def _setenv_args() -> list[str]:
    out: list[str] = []
    for key in _FORWARD_ENV:
        val = os.environ.get(key)
        if val:
            out.append(f"--setenv={key}={val}")
    return out


def _clamp_percent(value) -> int | None:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, n))


async def _spawn_detached(args: list[str]) -> int:
    """Launch a GUI app detached from us.

    When `systemd-run` is available we put the app in its own transient user
    service unit. That way:
      - The app's stdout/stderr land in its own journal stream, not the
        voiceassistant unit's (no more journal flooding from Spotify, etc.).
      - The app lives in its own cgroup, so its audio/IPC session is
        isolated from ours — PipeWire renegotiations triggered by the app
        don't kick our mic stream.
      - The app survives Jarvis restarts.

    Falls back to a raw setsid spawn if systemd-run isn't on PATH (e.g. in
    test environments).
    """
    if shutil.which("systemd-run") is not None:
        systemd_argv = [
            "systemd-run",
            "--user",
            "--quiet",
            "--collect",  # GC the unit when the app exits
            *_setenv_args(),
            "--",
            *args,
        ]
        proc = await asyncio.create_subprocess_exec(
            *systemd_argv,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            log.warning(
                "systemd-run failed (rc=%d): %s",
                proc.returncode,
                (stderr or b"").decode(errors="ignore").strip(),
            )
        return proc.pid

    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    return proc.pid


async def _run(args: list[str]) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    out = (stdout or b"").decode(errors="ignore") + (stderr or b"").decode(errors="ignore")
    return proc.returncode or 0, out


class LaunchApp:
    """Open an installed app.

    Resolution order:
      1. Configured alias (`actions.app_aliases`) — lets users override e.g.
         "terminal" → "kitty" regardless of what's installed.
      2. Direct binary on PATH (covers "steam", "blender", "obs", ...).
      3. XDG `.desktop` entry — covers Flatpaks and apps whose binary name
         differs from their display name.
    """

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        app_name = (slots.get("app") or "").strip().lower()
        if not app_name:
            return Response("Which app?", ok=False)

        alias = ctx.config.actions.app_aliases.get(app_name)
        if alias is not None:
            parts = shlex.split(alias)
            if shutil.which(parts[0]) is None:
                return Response(f"{parts[0]} isn't installed.", ok=False)
            await _spawn_detached(parts)
            return Response(f"Opening {app_name}.")

        argv = find_app(app_name)
        if argv is None:
            return Response(f"I couldn't find an app called {app_name}.", ok=False)
        await _spawn_detached(argv)
        return Response(f"Opening {app_name}.")


class SetVolume:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        pct = _clamp_percent(slots.get("percent"))
        if pct is None:
            return Response("I couldn't read the volume.", ok=False)
        if shutil.which("wpctl") is None:
            return Response("wpctl isn't installed.", ok=False)
        rc, _ = await _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{pct / 100:.2f}"])
        if rc != 0:
            return Response("Couldn't change the volume.", ok=False)
        return Response(f"Volume set to {pct} percent.")


class SetBrightness:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        pct = _clamp_percent(slots.get("percent"))
        if pct is None:
            return Response("I couldn't read the brightness.", ok=False)
        if shutil.which("brightnessctl") is None:
            return Response("brightnessctl isn't installed.", ok=False)
        rc, _ = await _run(["brightnessctl", "set", f"{pct}%"])
        if rc != 0:
            return Response("Couldn't change the brightness.", ok=False)
        return Response(f"Brightness set to {pct} percent.")


class LockScreen:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        if shutil.which("loginctl") is None:
            return Response("loginctl isn't available.", ok=False)
        await _run(["loginctl", "lock-session"])
        return Response("Locking.")


class OpenUrl:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        url = (slots.get("url") or "").strip()
        if not url:
            return Response("I need a URL.", ok=False)
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            # Allow bare domains like "github.com" by prepending https.
            if parsed.scheme == "" and "." in url and " " not in url:
                url = "https://" + url
            else:
                return Response("That doesn't look like a URL.", ok=False)
        await _spawn_detached(["xdg-open", url])
        return Response("Opening it now.")


class RunShell:
    """Disabled unless `actions.allow_shell` is true AND the command matches
    the configured allowlist (substring match on the first token)."""

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        if not ctx.config.actions.allow_shell:
            return Response("Shell commands are disabled.", ok=False)
        cmd = (slots.get("command") or "").strip()
        if not cmd:
            return Response("Which command?", ok=False)
        try:
            tokens = shlex.split(cmd)
        except ValueError:
            return Response("That command didn't parse.", ok=False)
        if not tokens:
            return Response("Empty command.", ok=False)
        head = tokens[0]
        allowed = ctx.config.actions.shell_allowlist
        if head not in allowed:
            log.warning("shell command blocked (not allowlisted): %s", head)
            return Response(f"{head} isn't on the allowlist.", ok=False)
        rc, out = await _run(tokens)
        if rc != 0:
            return Response(f"{head} exited with code {rc}.", ok=False)
        return Response("Done.")


class SuspendSystem:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        if shutil.which("systemctl") is None:
            return Response("systemctl isn't available.", ok=False)
        # Fire and forget — systemctl will return immediately, then the
        # machine goes down. Speak before we sleep so the user hears it.
        await _spawn_detached(["systemctl", "suspend"])
        return Response("Going to sleep.")


def _pictures_dir() -> Path:
    """Best-effort xdg Pictures dir; falls back to ~ if it's not there."""
    pics = Path.home() / "Pictures"
    return pics if pics.is_dir() else Path.home()


class Screenshot:
    """Takes a screenshot using grim (Wayland) or maim (X11), whichever's
    on PATH. Saves to ~/Pictures with a timestamped filename."""

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        out_dir = _pictures_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        out_path = out_dir / f"Screenshot-{stamp}.png"

        if shutil.which("grim"):
            args = ["grim", str(out_path)]
        elif shutil.which("maim"):
            args = ["maim", str(out_path)]
        else:
            return Response("No screenshot tool installed.", ok=False)

        rc, out = await _run(args)
        if rc != 0:
            log.warning("screenshot failed: %s", out.strip())
            return Response("Couldn't take the screenshot.", ok=False)
        return Response(f"Saved to {out_path.name}.")


# Re-export so __init__ can import cleanly.
__all__ = [
    "LaunchApp",
    "LockScreen",
    "OpenUrl",
    "RunShell",
    "Screenshot",
    "SetBrightness",
    "SetVolume",
    "SuspendSystem",
]
