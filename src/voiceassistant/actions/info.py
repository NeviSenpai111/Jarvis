from __future__ import annotations

from datetime import datetime

from voiceassistant.actions.base import ActionContext, Response


def _now() -> datetime:
    return datetime.now()


class GetTime:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        now = _now()
        # 12-hour with no leading zero, lowercase am/pm, e.g. "3:42 pm".
        spoken = now.strftime("%-I:%M %p").lower()
        return Response(f"It's {spoken}.")


class GetDate:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        now = _now()
        # "Wednesday, May 14".
        spoken = now.strftime("%A, %B %-d")
        return Response(f"Today is {spoken}.")
