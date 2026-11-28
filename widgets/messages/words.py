"""The shared message machinery's answers in his language: one door to the UI pack (`widgets.messages.<key>`)."""
from __future__ import annotations

from widgets.say import say as _app_say


def say(key: str, default: str, **kw) -> str:
    return _app_say("messages", key, default, **kw)
