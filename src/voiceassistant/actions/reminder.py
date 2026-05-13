from __future__ import annotations

from datetime import datetime

from dateutil import parser as dateparser

from voiceassistant.actions.base import ActionContext, Response


class SetReminder:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        when_raw = slots.get("when")
        text = (slots.get("text") or "").strip()
        if not when_raw or not text:
            return Response("I need both a time and what to remind you about.", ok=False)
        try:
            when = dateparser.parse(str(when_raw))
        except (ValueError, dateparser.ParserError):
            return Response("I couldn't understand that time.", ok=False)
        if when is None:
            return Response("I couldn't understand that time.", ok=False)
        if when < datetime.now():
            return Response("That time is in the past.", ok=False)
        await ctx.storage.add_scheduled("reminder", text, when)
        return Response(f"I'll remind you to {text} at {when.strftime('%-I:%M %p').lower()}.")
