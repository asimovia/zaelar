"""What an old card held, as orders to the widget that takes its place. One entry for each rebuilt widget; read once."""
from __future__ import annotations


def _timer(old: dict, now: int) -> list[tuple[str, dict]]:
    total, label = int(old.get("target_seconds") or 0), str(old.get("label") or "")[:40] or None
    left = total - int(now - float(old.get("started_at") or now)) if old.get("running") else int(old.get("remaining") or 0)
    if left <= 0:
        return []
    held = [] if old.get("running") else [("pause", {"id": None})]
    return [("set_timer", {"seconds": left, "label": label}), *held]


OLD = {"timer": _timer}
