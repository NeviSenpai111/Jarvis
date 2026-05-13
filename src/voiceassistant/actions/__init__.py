from __future__ import annotations

from voiceassistant.actions.base import ActionContext, ActionHandler, Response
from voiceassistant.actions.notes import TakeNote
from voiceassistant.actions.reminder import SetReminder
from voiceassistant.actions.system import (
    LaunchApp,
    LockScreen,
    OpenUrl,
    RunShell,
    SetBrightness,
    SetVolume,
)
from voiceassistant.actions.timer import SetTimer

__all__ = [
    "ActionContext",
    "ActionHandler",
    "Response",
    "default_handlers",
]


def default_handlers() -> dict[str, ActionHandler]:
    return {
        "set_timer": SetTimer(),
        "set_reminder": SetReminder(),
        "take_note": TakeNote(),
        "launch_app": LaunchApp(),
        "set_volume": SetVolume(),
        "set_brightness": SetBrightness(),
        "lock_screen": LockScreen(),
        "open_url": OpenUrl(),
        "run_shell": RunShell(),
    }
