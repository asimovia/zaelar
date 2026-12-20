"""Remind only the last question delivered. Each row keeps its own mute flag and three doubling rounds."""
from __future__ import annotations

def last_told(asks: list[dict], told_at) -> tuple[dict, float] | None:
    """The open question told to him last, with when; None when none was delivered."""
    def clock(a):
        created, saved = float(a.get("created") or 0), float(a.get("told_at") or 0)
        return max(saved if saved >= created else 0, told_at(a["ask_id"], since=created) or 0)
    told = ((a, clock(a)) for a in asks if a.get("ask_id"))
    return max((pair for pair in told if pair[1] > 0), key=lambda x: x[1], default=None)


def due(asks: list[dict], now: float, after_s: float, open_: bool, told_at) -> tuple[dict, int, float] | None:
    """While present, count each doubling interval from the latest delivery or attempt."""
    if not open_ or after_s <= 0 or (got := last_told(asks, told_at)) is None:
        return None
    a, told = got
    st = a.get("reminder") or {}
    k = int(st.get("round") or 0)
    if not st.get("enabled", True) or k >= 3 or now - max(float(st.get("at") or 0), told) < after_s * 2 ** k:
        return None
    return a, k + 1, max(float(st.get("at") or 0), told)


async def beat(now: float, say) -> dict | None:
    """Remind once per round, never pushed or owed."""

    from nucleo import style_policy
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import notices
    from voice import screens
    asks = worker_api_asks.open_asks()
    got = due(asks, now, style_policy.remind_after_s(), bool(screens.open_screens()), asked_last.told_at)
    if got is None:
        return None
    a, k, base = got
    line = say("worker_ask_reminder", question=str(a.get("question") or ""))
    from nucleo.pulse import ran
    detail = dict(task_id=a["task_id"], ask_id=a["ask_id"], reminder_gen=a.get("gen"), reminder_round=k)
    if not current(detail, now):
        return None
    suffix = f":g{a['gen']}" if a.get("gen") else ""
    out = await ran.run("ask_reminder", a["ask_id"], "presence", lambda: notices.notify(
        "zaelar", line, key=f"ask:{a['ask_id']}:r{k}:{int(base)}{suffix}", task_id=a["task_id"],
        detail=detail, asks_=False, push_=False, ephemeral=True), round=k)
    if (state := (out or {}).get("state")) in ("spoken", "shown", "dropped"):
        record(detail, now, delivered=state != "dropped")
    return out


def current(detail, now):
    """A reminder has no value after its original question stops waiting, is claimed or muted."""
    from nucleo.circuit import asker, ledger
    uid, aid = detail["task_id"], detail["ask_id"]
    row, art = ledger.get(uid) or {}, asker.artefact(uid)
    if (row.get("state") == "waiting" and row.get("waiting_for") == ledger.USER_ANSWER
            and row.get("ask_id") == aid == art.get("ask_id") and art.get("state") == "pending"
            and art.get("gen") == detail["reminder_gen"] and not (art.get("claim") or {}).get("state")
            and (not row.get("deadline") or row["deadline"] > now) and (art.get("reminder") or {}).get("enabled", True)):
        return art


def record(detail, now, *, delivered: bool):
    """A drop delays the next attempt without spending a round. A claim waits for speech."""
    from nucleo.circuit import asker
    k = detail["reminder_round"]
    if (art := current(detail, now)) and (art.get("reminder") or {}).get("round", 0) == k - 1:
        asker.keep(detail["task_id"], {**art, "reminder": {"enabled": True, "round": k if delivered else k - 1, "at": now}}, waiting=True)
