from __future__ import annotations

from datetime import datetime, timedelta

from voiceassistant.actions.base import ActionContext, Response


def _format_duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        base = f"{minutes} minute{'s' if minutes != 1 else ''}"
        return base if sec == 0 else f"{base} {sec} second{'s' if sec != 1 else ''}"
    hours, minutes = divmod(minutes, 60)
    parts = [f"{hours} hour{'s' if hours != 1 else ''}"]
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    return " ".join(parts)


class SetTimer:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        seconds_raw = slots.get("duration_seconds")
        try:
            seconds = int(seconds_raw)
        except (TypeError, ValueError):
            return Response("I couldn't figure out how long.", ok=False)
        if seconds <= 0:
            return Response("That duration is too short.", ok=False)
        if seconds > 24 * 3600:
            return Response("Timers max out at 24 hours.", ok=False)
        fires_at = datetime.now() + timedelta(seconds=seconds)
        await ctx.storage.add_scheduled("timer", None, fires_at)
        return Response(f"Timer set for {_format_duration(seconds)}.")
