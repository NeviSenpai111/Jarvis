from __future__ import annotations

import re
from datetime import datetime

from voiceassistant.actions.base import ActionContext, Response

# Lines written by TakeNote look like "- 2026-05-14 15:32  buy milk".
# Strip the bullet + ISO timestamp so the spoken reply is just the content.
_PREFIX_RE = re.compile(r"^-\s*\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\s+")


def _strip_prefix(line: str) -> str:
    return _PREFIX_RE.sub("", line).strip()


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


class ReadNote:
    """Speaks the most recent N notes (default 1). The wake/STT loop can
    only handle short replies cleanly, so we cap at 5."""

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        path = ctx.config.actions.notes_path
        if not path.exists():
            return Response("You haven't taken any notes yet.", ok=False)

        try:
            count = int(slots.get("count") or 1)
        except (TypeError, ValueError):
            count = 1
        count = max(1, min(5, count))

        lines = [
            line.rstrip("\n")
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not lines:
            return Response("Your notes file is empty.", ok=False)

        last = [_strip_prefix(line) for line in lines[-count:]]
        if count == 1:
            return Response(f"Your last note: {last[0]}.")
        joined = "; ".join(last)
        return Response(f"Your last {count} notes: {joined}.")
