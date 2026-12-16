"""Remind only the last question delivered. Each row keeps its own mute flag and three doubling rounds."""
from __future__ import annotations

def last_told(asks: list[dict], told_at) -> tuple[dict, float] | None:
    """The open question told to him last, with when; None when none was delivered."""
    told = [(a, max(float(a.get("told_at") or 0), told_at(a["ask_id"]) or 0)) for a in asks if a.get("ask_id")]
    told = [(a, t) for a, t in told if t > 0]
    return max(told, key=lambda x: x[1]) if told else None


def due(asks: list[dict], now: float, after_s: float, open_: bool, told_at) -> tuple[dict, int, float] | None:
    """`(ask, round, base)` to re-tell now, or None: an interface open, the last told question, its round's time come —
    `after_s` after the tell it counts from, then twice that, four times…"""
    if not open_ or after_s <= 0 or (got := last_told(asks, told_at)) is None:
        return None
    a, told = got
    st = a.get("reminder") or {}
    k = int(st.get("round") or 0)
    if not st.get("enabled", True) or k >= 3 or now - max(float(st.get("at") or 0), told) < after_s * 2 ** k:
        return None
    return a, k + 1, told


async def beat(now: float, say) -> dict | None:
    """Re-tell the last told open question if its round came (`notices.notify`, keyed per round: once). Painted or
    said, never pushed and never owed: a reminder nobody sees is worth nothing later."""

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
    out = await ran.run("ask_reminder", a["ask_id"], "presence", lambda: notices.notify(
        "zaelar", line, key=f"ask:{a['ask_id']}:r{k}:{int(base)}", task_id=str(a.get("task_id") or ""),
        detail={"ask_id": a["ask_id"]}, asks_=False, push_=False, ephemeral=True), round=k)
    from nucleo.circuit import asker
    uid = a["task_id"]
    art = asker.artefact(uid)
    if art.get("ask_id") == a["ask_id"] and art.get("state") == "pending" and (art.get("reminder") or {}).get("enabled", True):
        asker.keep(uid, {**art, "reminder": {"enabled": True, "round": k, "at": now}})
    return out
