from __future__ import annotations

from voiceassistant.actions.base import ActionContext, ActionHandler, Response
from voiceassistant.actions.info import GetDate, GetTime
from voiceassistant.actions.manage import ManageScheduled
from voiceassistant.actions.media import MediaControl
from voiceassistant.actions.notes import ReadNote, TakeNote
from voiceassistant.actions.reminder import SetReminder
from voiceassistant.actions.system import (
    LaunchApp,
    LockScreen,
    OpenUrl,
    RunShell,
    Screenshot,
    SetBrightness,
    SetVolume,
    SuspendSystem,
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
        "read_note": ReadNote(),
        "launch_app": LaunchApp(),
        "set_volume": SetVolume(),
        "set_brightness": SetBrightness(),
        "lock_screen": LockScreen(),
        "open_url": OpenUrl(),
        "run_shell": RunShell(),
        "media_control": MediaControl(),
        "get_time": GetTime(),
        "get_date": GetDate(),
        "manage_scheduled": ManageScheduled(),
        "suspend_system": SuspendSystem(),
        "take_screenshot": Screenshot(),
    }
