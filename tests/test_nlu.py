from __future__ import annotations

import json
from datetime import datetime

import pytest

from voiceassistant.nlu import NLU, Intent


def _fixed_now() -> datetime:
    return datetime(2026, 5, 13, 12, 0, 0)


@pytest.fixture
def nlu(monkeypatch, fake_ollama) -> NLU:
    n = NLU(
        host="http://x",
        model="test",
        timeout_seconds=1.0,
        app_aliases={"firefox": "firefox"},
        now_fn=_fixed_now,
    )
    n.client = fake_ollama
    return n


async def test_set_timer(nlu, fake_ollama):
    fake_ollama.responses["set a timer for ten minutes"] = {
        "intent": "set_timer",
        "slots": {"duration_seconds": 600},
        "spoken_reply": "Timer set for ten minutes.",
    }
    intent = await nlu.parse("set a timer for ten minutes")
    assert intent.name == "set_timer"
    assert intent.slots == {"duration_seconds": 600}
    assert "ten minutes" in intent.spoken_reply


async def test_unknown_returns_unknown(nlu, fake_ollama):
    fake_ollama.responses["*"] = {"intent": "set_timer", "slots": {}, "spoken_reply": ""}
    intent = await nlu.parse("")
    assert intent.name == "unknown"


async def test_ollama_failure_is_graceful(nlu, fake_ollama):
    fake_ollama.fail = True
    intent = await nlu.parse("anything at all")
    assert intent.name == "unknown"
    assert "offline" in intent.spoken_reply.lower()


async def test_invalid_intent_name_falls_back(nlu, fake_ollama):
    fake_ollama.responses["*"] = {"intent": "definitely_not_real", "slots": {}, "spoken_reply": "huh"}
    intent = await nlu.parse("do the thing")
    assert intent.name == "unknown"


def test_parse_json_handles_malformed():
    intent = NLU._parse_json("not json at all")
    assert isinstance(intent, Intent)
    assert intent.name == "unknown"


def test_parse_json_normalizes_slots():
    intent = NLU._parse_json(json.dumps({"intent": "set_timer", "slots": "oops", "spoken_reply": "x"}))
    assert intent.slots == {}
