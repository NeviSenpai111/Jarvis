from __future__ import annotations

import asyncio
import logging
import shutil

log = logging.getLogger(__name__)


async def notify(title: str, body: str = "", urgency: str = "normal", icon: str = "audio-input-microphone") -> None:
    """Fire-and-forget desktop notification via notify-send."""
    if shutil.which("notify-send") is None:
        log.warning("notify-send not found; skipping notification: %s", title)
        return
    args = ["notify-send", "--app-name=voiceassistant", f"--urgency={urgency}", f"--icon={icon}", title]
    if body:
        args.append(body)
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
    except Exception as exc:
        log.warning("notify-send failed: %s", exc)
