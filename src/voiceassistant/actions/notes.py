from __future__ import annotations

from datetime import datetime

from voiceassistant.actions.base import ActionContext, Response


class TakeNote:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        text = (slots.get("text") or "").strip()
        if not text:
            return Response("The note was empty.", ok=False)
        path = ctx.config.actions.notes_path
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"- {stamp}  {text}\n")
        return Response("Noted.")
