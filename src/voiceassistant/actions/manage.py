from __future__ import annotations

from datetime import datetime

from voiceassistant.actions.base import ActionContext, Response
from voiceassistant.storage import ScheduledItem

_VALID_KINDS = ("timer", "reminder")


def _normalize_kind(slots: dict) -> str | None:
    kind = (slots.get("kind") or "").strip().lower()
    if kind in _VALID_KINDS:
        return kind
    # "both" / "all" / "" → no filter
    return None


def _humanize_delta(seconds: int) -> str:
    if seconds <= 0:
        return "any moment now"
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        if sec >= 30:
            minutes += 1
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours, minutes = divmod(minutes, 60)
    base = f"{hours} hour{'s' if hours != 1 else ''}"
    if minutes:
        base += f" and {minutes} minute{'s' if minutes != 1 else ''}"
    return base


def _describe(item: ScheduledItem, now: datetime) -> str:
    remaining = int((item.fires_at - now).total_seconds())
    when = _humanize_delta(remaining)
    if item.kind == "reminder" and item.text:
        return f"{item.text} in {when}"
    return f"a timer in {when}"


class ManageScheduled:
    """List / cancel / time-left for pending timers and reminders."""

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        operation = (slots.get("operation") or "").strip().lower()
        kind = _normalize_kind(slots)
        now = datetime.now()

        if operation in ("list", "show", "what"):
            items = await ctx.storage.list_pending(kind)
            if not items:
                return Response("You have nothing scheduled." if kind is None
                                else f"No {kind}s scheduled.")
            parts = [_describe(it, now) for it in items]
            if len(parts) == 1:
                return Response(f"You have {parts[0]}.")
            return Response("You have " + "; ".join(parts) + ".")

        if operation in ("time_left", "remaining", "how_long"):
            items = await ctx.storage.list_pending(kind or "timer")
            if not items:
                return Response("You don't have any timers running.", ok=False)
            # Speak the next-to-fire one.
            nxt = items[0]
            remaining = int((nxt.fires_at - now).total_seconds())
            return Response(f"About {_humanize_delta(remaining)} left.")

        if operation in ("cancel", "cancel_latest", "stop"):
            cancelled = await ctx.storage.cancel_latest(kind)
            if cancelled is None:
                return Response("Nothing to cancel.", ok=False)
            label = "reminder" if cancelled.kind == "reminder" else "timer"
            return Response(f"Cancelled your {label}.")

        if operation in ("cancel_all", "clear", "clear_all"):
            n = await ctx.storage.cancel_pending(kind)
            if n == 0:
                return Response("Nothing to cancel.", ok=False)
            return Response(f"Cancelled {n} item{'s' if n != 1 else ''}.")

        return Response("I didn't catch that.", ok=False)
