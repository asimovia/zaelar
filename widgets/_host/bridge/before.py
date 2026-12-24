"""What an old card was, for the widget that takes its place: what it held, as orders, and how its acts were judged. One entry in
each table for each rebuilt widget that ships with the engine."""
from __future__ import annotations


def _timer(old: dict, now: int) -> list[tuple[str, dict]]:
    total, label = int(old.get("target_seconds") or 0), str(old.get("label") or "")[:40] or None
    left = total - int(now - float(old.get("started_at") or now)) if old.get("running") else int(old.get("remaining") or 0)
    if left <= 0:
        return []
    held = [] if old.get("running") else [("pause", {"id": None})]
    return [("set_timer", {"seconds": left, "label": label}), *held]


OLD = {"timer": _timer}

#: widget → act → the class of the act of the old card with which he gave that same order. The present core reads his words again
#: before an `add`, an `edit` or a `remove`: an order it did not judge is not judged for being rebuilt. One he could not give has no
#: class here, and is judged by what it does.
CLASSES = {"timer": {"set_timer": "control", "add_time": "control",         # both were `set`, the one way to change how long is left
                     "pause": "control", "resume": "control", "stop": "control"}}       # `pause`, `start`, `reset`
