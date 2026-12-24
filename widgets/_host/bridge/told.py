"""What a widget says without being asked, by the one door of notices. It is kept until the door has it, and told once."""
from __future__ import annotations

import time

AGAIN_S = 60                            # handed over and not written there: it is tried again after this long
_handed: dict[str, float] = {}


def tell(title: str, inner: str, number: int, body: dict, now: int, done) -> None:
    """`done()` when it needs no more: the door has written it down, or it is too late to be of use. Until then it is asked at each look."""
    from nucleo.pulse import notices, say_soon
    key = f"wh:{inner}:{number}:{body['until']}"
    if body["until"] < now or notices.by_key(key) is not None:
        _handed.pop(key, None)
        done()
        return
    if time.monotonic() - _handed.get(key, -AGAIN_S) < AGAIN_S:
        return
    detail = {"origin": inner, **({"interrupts": "rule"} if body["urgency"] == "now" else {})}
    if say_soon.notify_soon(body["text"], key=key, title=title, kind="reminder", detail=detail):
        if body["ring"] and key not in _handed:
            _ring(inner)
        _handed[key] = time.monotonic()         # with nobody to tell it to yet, it stays and the next look tells it


def _ring(inner: str) -> None:
    from voice.observer import emit
    emit("widget", "ring", extra={"id": inner})
