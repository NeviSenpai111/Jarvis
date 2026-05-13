from __future__ import annotations

from voiceassistant.actions.base import ActionContext, Response
from voiceassistant.dispatcher import Dispatcher
from voiceassistant.nlu import Intent


class FakeHandler:
    def __init__(self, response: Response) -> None:
        self.response = response
        self.calls: list[dict] = []

    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        self.calls.append(slots)
        return self.response


class RaisingHandler:
    async def execute(self, slots: dict, ctx: ActionContext) -> Response:
        raise RuntimeError("boom")


async def test_unknown_intent_returns_failure(ctx: ActionContext):
    dispatcher = Dispatcher({}, ctx)
    response = await dispatcher.dispatch(Intent("unknown", {}, "what?"))
    assert response.ok is False
    assert response.text == "what?"


async def test_missing_handler_returns_failure(ctx: ActionContext):
    dispatcher = Dispatcher({}, ctx)
    response = await dispatcher.dispatch(Intent("set_timer", {}, "ok"))
    assert response.ok is False


async def test_handler_success_prefers_spoken_reply(ctx: ActionContext):
    handler = FakeHandler(Response("handler text", ok=True))
    dispatcher = Dispatcher({"set_timer": handler}, ctx)
    response = await dispatcher.dispatch(Intent("set_timer", {"x": 1}, "fancy nlu reply"))
    assert response.ok is True
    assert response.text == "fancy nlu reply"
    assert handler.calls == [{"x": 1}]


async def test_handler_exception_is_swallowed(ctx: ActionContext):
    dispatcher = Dispatcher({"set_timer": RaisingHandler()}, ctx)
    response = await dispatcher.dispatch(Intent("set_timer", {}, ""))
    assert response.ok is False
