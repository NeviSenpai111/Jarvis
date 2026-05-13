from __future__ import annotations

import logging

from voiceassistant.actions.base import ActionContext, ActionHandler, Response
from voiceassistant.nlu import Intent

log = logging.getLogger(__name__)


class Dispatcher:
    def __init__(self, handlers: dict[str, ActionHandler], ctx: ActionContext) -> None:
        self.handlers = handlers
        self.ctx = ctx

    async def dispatch(self, intent: Intent) -> Response:
        if intent.name == "unknown":
            text = intent.spoken_reply or "I didn't catch that."
            return Response(text, ok=False)
        handler = self.handlers.get(intent.name)
        if handler is None:
            log.warning("no handler registered for intent: %s", intent.name)
            return Response("I don't know how to do that yet.", ok=False)
        try:
            response = await handler.execute(intent.slots, self.ctx)
        except Exception as exc:
            log.exception("action %s failed: %s", intent.name, exc)
            return Response("Something went wrong.", ok=False)
        # If the action succeeded and the NLU produced a richer reply, prefer it.
        if response.ok and intent.spoken_reply:
            return Response(intent.spoken_reply, ok=True)
        return response
