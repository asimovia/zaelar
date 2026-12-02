"""A group's invite link, held in MEMORY and nowhere else (V2-955 M5c).

A link is a key: whoever holds it enters the group. It is read from the platform only when he asks to see it, and
what the connector read waits HERE for the screen that asked — never in the messaging store, never on a bus event,
never in a log line. It is dropped after `TTL_S`, when it is revoked, and with the process.
"""
from __future__ import annotations

import time

TTL_S = 300
_BOX: dict[tuple[str, str], tuple[str, float]] = {}


def put(platform: str, chat_id, link: str) -> None:
    if link:
        _BOX[(str(platform), str(chat_id))] = (str(link), time.time())


def get(platform: str, chat_id) -> str:
    link, at = _BOX.get((str(platform), str(chat_id)), ("", 0.0))
    if link and time.time() - at > TTL_S:
        drop(platform, chat_id)
        return ""
    return link


def left(platform: str, chat_id) -> float:
    """Seconds this link is still held for (0 when it is not)."""
    link, at = _BOX.get((str(platform), str(chat_id)), ("", 0.0))
    return max(0.0, TTL_S - (time.time() - at)) if link else 0.0


def drop(platform: str, chat_id) -> None:
    _BOX.pop((str(platform), str(chat_id)), None)
