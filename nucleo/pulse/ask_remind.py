"""Only fresh input can revisit the last delivered question. Mute and round count belong to its row."""
from __future__ import annotations

from nucleo.pulse.notice_ask import current

def last_told(asks: list[dict], told_at) -> tuple[dict, float] | None:
    """The open question told to him last, with when; None when none was delivered."""
    def clock(a):
        created, saved = float(a.get("created") or 0), float(a.get("told_at") or 0)
        return max(saved if saved >= created else 0, told_at(a["ask_id"], since=created) or 0)
    told = ((a, clock(a)) for a in asks if a.get("ask_id"))
    return max((pair for pair in told if pair[1] > 0), key=lambda x: x[1], default=None)


def due(asks: list[dict], now: float, after_s: float, open_: bool, told_at) -> tuple[dict, int, float] | None:
    if not open_ or after_s <= 0 or (got := last_told(asks, told_at)) is None:
        return None
    a, told = got
    st = a.get("reminder") or {}
    k = int(st.get("round") or 0)
    base = max(float(st.get("at") or 0), told)
    if not st.get("enabled", True) or k >= 3 or now - base < after_s * 2 ** k:
        return None
    return a, k + 1, base


async def beat(now: float, say, *, since: float) -> dict | None:
    """The preference sets a minimum. Only fresh input after it elapsed offers a chance to remind."""
    from nucleo import style_policy
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import notices, ran
    from voice import screens
    at = screens.last_input_ms()
    if at is None or not since * 1000 < at <= now * 1000 or not screens.open_screens():
        return None
    got = due(worker_api_asks.open_asks(), at / 1000, style_policy.remind_after_s(), True, asked_last.told_at)
    if got is None:
        return None
    a, k, base = got
    line = say("worker_ask_reminder", question=str(a.get("question") or ""))
    detail = dict(task_id=a["task_id"], ask_id=a["ask_id"], reminder_gen=a.get("gen"), reminder_round=k)
    if not current(detail, now):
        return None
    suffix = f":g{a['gen']}" if a.get("gen") else ""
    out = await ran.run("ask_reminder", a["ask_id"], "presence", lambda: notices.notify(
        "zaelar", line, key=f"ask:{a['ask_id']}:r{k}:{int(base)}{suffix}", task_id=a["task_id"],
        detail=detail, asks_=False, push_=False, ephemeral=True), round=k, input_age_ms=round(now * 1000 - at))
    if (state := (out or {}).get("state")) in ("spoken", "shown", "dropped"):
        record(detail, now, delivered=state != "dropped")
    return out


def record(detail, now, *, delivered: bool):
    """A drop delays the next attempt without spending a round. A claim waits for speech."""
    from nucleo.circuit import asker
    k = detail["reminder_round"]
    if (art := current(detail, now)) and (art.get("reminder") or {}).get("round", 0) == k - 1:
        asker.keep(detail["task_id"], {**art, "reminder": {"enabled": True, "round": k if delivered else k - 1, "at": now}}, waiting=True)
