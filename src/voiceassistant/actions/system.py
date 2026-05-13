from __future__ import annotations

import asyncio
import logging
import shlex
import shutil
from urllib.parse import urlparse

from voiceassistant.actions.base import ActionContext, Response

log = logging.getLogger(__name__)


def _clamp_percent(value) -> int | None:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, n))


async def _spawn_detached(args: list[str]) -> int:
    """Launch a GUI app detached from us, so it survives if we restart."""
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    # We don't await — fire and forget.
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
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        app_name = (slots.get("app") or "").strip().lower()
        if not app_name:
            return Response("Which app?", ok=False)
        command = ctx.config.actions.app_aliases.get(app_name)
        if command is None:
            return Response(f"I don't know an app called {app_name}.", ok=False)
        parts = shlex.split(command)
        if shutil.which(parts[0]) is None:
            return Response(f"{parts[0]} isn't installed.", ok=False)
        await _spawn_detached(parts)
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


# Re-export so __init__ can import cleanly.
__all__ = [
    "LaunchApp",
    "LockScreen",
    "OpenUrl",
    "RunShell",
    "SetBrightness",
    "SetVolume",
]
