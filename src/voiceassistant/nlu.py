from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import ollama

log = logging.getLogger(__name__)


@dataclass(slots=True)
class Intent:
    name: str
    slots: dict[str, Any]
    spoken_reply: str


SUPPORTED_INTENTS = (
    "set_timer",
    "set_reminder",
    "take_note",
    "launch_app",
    "set_volume",
    "set_brightness",
    "lock_screen",
    "run_shell",
    "open_url",
    "unknown",
)


def _system_prompt(now: datetime, app_aliases: dict[str, str]) -> str:
    aliases = ", ".join(sorted(app_aliases)) or "(none configured)"
    return f"""You are the NLU layer of a local voice assistant on Arch Linux.
Convert the user's transcribed utterance into JSON with exactly these keys:
  - "intent": one of {list(SUPPORTED_INTENTS)}
  - "slots": object with intent-specific keys (see below)
  - "spoken_reply": short, friendly confirmation in the first person, max 1 sentence

Current local datetime: {now.isoformat(timespec="seconds")}.
Known app aliases for launch_app: {aliases}.

Slot schemas:
  set_timer       {{"duration_seconds": int}}
  set_reminder    {{"when": ISO-8601 local datetime, "text": string}}
  take_note       {{"text": string}}
  launch_app      {{"app": string (must be one of the known aliases)}}
  set_volume      {{"percent": int 0..100}}
  set_brightness  {{"percent": int 0..100}}
  lock_screen     {{}}
  run_shell       {{"command": string}}
  open_url        {{"url": string}}
  unknown         {{}}

Rules:
  - Output ONLY valid JSON. No prose, no markdown fences.
  - Resolve relative times against "Current local datetime".
  - If the utterance does not clearly match any intent, return "unknown".
  - Never invent app names; only use ones from the alias list.
  - For run_shell, refuse anything that looks dangerous (rm -rf, dd, shutdown,
    sudo, curl|sh, etc.) by returning "unknown" instead.

Examples:
  "set a timer for ten minutes"
    -> {{"intent":"set_timer","slots":{{"duration_seconds":600}},"spoken_reply":"Timer set for ten minutes."}}
  "remind me to call mom at 3pm"
    -> {{"intent":"set_reminder","slots":{{"when":"<today>T15:00:00","text":"call mom"}},"spoken_reply":"I'll remind you at 3 PM."}}
  "open firefox"
    -> {{"intent":"launch_app","slots":{{"app":"firefox"}},"spoken_reply":"Opening Firefox."}}
"""


class NLU:
    def __init__(
        self,
        host: str,
        model: str,
        timeout_seconds: float = 15.0,
        app_aliases: dict[str, str] | None = None,
        now_fn=datetime.now,
    ) -> None:
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.app_aliases = app_aliases or {}
        self._now = now_fn
        self.client = ollama.AsyncClient(host=host, timeout=timeout_seconds)

    async def parse(self, utterance: str) -> Intent:
        if not utterance.strip():
            return Intent("unknown", {}, "I didn't catch that.")
        try:
            response = await self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": _system_prompt(self._now(), self.app_aliases)},
                    {"role": "user", "content": utterance},
                ],
                format="json",
                options={"temperature": 0.1},
            )
        except Exception as exc:
            log.error("NLU call failed: %s", exc)
            return Intent("unknown", {}, "Sorry, my brain is offline.")

        content = response["message"]["content"]
        return self._parse_json(content)

    @staticmethod
    def _parse_json(content: str) -> Intent:
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            log.warning("NLU returned non-JSON: %s (%s)", content, exc)
            return Intent("unknown", {}, "I didn't catch that.")

        name = data.get("intent", "unknown")
        if name not in SUPPORTED_INTENTS:
            log.warning("NLU returned unknown intent name: %s", name)
            name = "unknown"
        slots = data.get("slots") or {}
        reply = data.get("spoken_reply") or ""
        if not isinstance(slots, dict):
            slots = {}
        return Intent(name=name, slots=slots, spoken_reply=str(reply))
