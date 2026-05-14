from __future__ import annotations

import asyncio
import logging
import shutil

from voiceassistant.actions.base import ActionContext, Response

log = logging.getLogger(__name__)


# Maps NLU slot values to playerctl subcommands. Multiple aliases map to the
# same subcommand so the LLM doesn't have to be exact.
_PLAYERCTL_CMDS: dict[str, str] = {
    "play": "play",
    "resume": "play",
    "unpause": "play",
    "pause": "pause",
    "toggle": "play-pause",
    "play_pause": "play-pause",
    "playpause": "play-pause",
    "next": "next",
    "skip": "next",
    "previous": "previous",
    "prev": "previous",
    "back": "previous",
    "stop": "stop",
}


class MediaControl:
    """Drives whatever MPRIS player is currently active (Spotify, mpv,
    Firefox, etc.) via `playerctl`."""

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        raw = (slots.get("action") or "").strip().lower().replace("-", "_")
        sub = _PLAYERCTL_CMDS.get(raw)
        if sub is None:
            return Response("I don't know that media command.", ok=False)
        if shutil.which("playerctl") is None:
            return Response("playerctl isn't installed.", ok=False)

        proc = await asyncio.create_subprocess_exec(
            "playerctl",
            sub,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        # playerctl talks to MPRIS over D-Bus; if the player ignores the
        # request the call can hang. 5 s is way more than a healthy round-trip.
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=5.0)
        except asyncio.TimeoutError:
            log.warning("playerctl %s timed out", sub)
            proc.kill()
            await proc.wait()
            return Response("The media player isn't responding.", ok=False)
        if proc.returncode != 0:
            msg = (stderr or b"").decode(errors="ignore").strip()
            log.warning("playerctl %s failed: %s", sub, msg)
            if "No players" in msg:
                return Response("Nothing's playing.", ok=False)
            return Response("Couldn't reach the media player.", ok=False)

        spoken = {
            "play": "Playing.",
            "pause": "Paused.",
            "play-pause": "Toggled.",
            "next": "Skipping.",
            "previous": "Going back.",
            "stop": "Stopped.",
        }[sub]
        return Response(spoken)
