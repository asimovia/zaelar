"""The pulse REMINDS him of the question a worker waits on — it never asks one (T-pulse-tells-him §5, operator 2026-12-11).

The question is the worker's: it asked through the interface inside its playbook, and only its own run decides,
resumes or ends anything (CRIT-T2f). The pulse only re-tells the open question told to him LAST, once per round,
while an interface session is open (`voice/screens.open_screens`, the one owner of presence): «you have not answered
this — do we go on?». The last told only, so the question he was told last never moves backwards (CRIT-C13, operator's
yes 2026-12-11). Every interface closed: nothing — no push, nothing owed; the return digest tells it when he is back.

Rounds count from when it was TOLD (`circuit/asked_last.told_at`, the one owner of «told»), never from when it was
asked: told on his return, it is not reminded seconds later. They double from `style_policy.remind_after_s` (his
rule; 0 = never); told again by anything else (the relay, the digest, his screen), they start over. A round is keyed
`ask:<ask_id>:r<k>:<told>` in the ledger, so it is said once whatever the beat; a restart knows nothing told — nothing
is reminded until it is told again.
"""
from __future__ import annotations

#: ask_id → {"base": the tell the rounds count from, "k": reminders sent since, "at": when the last one was sent}
_rounds: dict[str, dict] = {}


def last_told(asks: list[dict], told_at) -> tuple[dict, float] | None:
    """The open question told to him last, with when; None when none of them was told in this process."""
    told = [(a, told_at(a["ask_id"])) for a in asks if a.get("ask_id")]
    told = [(a, t) for a, t in told if t > 0]
    return max(told, key=lambda x: x[1]) if told else None


def due(asks: list[dict], now: float, after_s: float, open_: bool, told_at) -> tuple[dict, int, float] | None:
    """`(ask, round, base)` to re-tell now, or None: an interface open, the last told question, its round's time come —
    `after_s` after the tell it counts from, then twice that, four times…"""
    if not open_ or after_s <= 0 or (got := last_told(asks, told_at)) is None:
        return None
    a, told = got
    st = _rounds.get(a["ask_id"])
    if st is None or told > st["at"]:                       # told anew by anything but a reminder: start over
        st = _rounds[a["ask_id"]] = {"base": told, "k": 0, "at": told}
    if now - st["base"] < after_s * (2 ** st["k"]):
        return None
    return a, st["k"] + 1, st["base"]


async def beat(now: float, say) -> dict | None:
    """Re-tell the last told open question if its round came (`notices.notify`, keyed per round: once). Painted or
    said, never pushed and never owed: a reminder nobody sees is worth nothing later."""
    import time

    from nucleo import style_policy
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import notices
    from voice import screens
    asks = worker_api_asks.open_asks()
    for gone in set(_rounds) - {a.get("ask_id") for a in asks}:
        _rounds.pop(gone)                                      # answered or ended: its rounds go with it
    got = due(asks, now, style_policy.remind_after_s(), bool(screens.open_screens()), asked_last.told_at)
    if got is None:
        return None
    a, k, base = got
    line = say("worker_ask_reminder", question=str(a.get("question") or ""))
    from nucleo.pulse import ran
    out = await ran.run("ask_reminder", a["ask_id"], "presence", lambda: notices.notify(
        "zaelar", line, key=f"ask:{a['ask_id']}:r{k}:{int(base)}", task_id=str(a.get("task_id") or ""),
        detail={"ask_id": a["ask_id"]}, asks_=False, push_=False, ephemeral=True), round=k)
    _rounds[a["ask_id"]].update(k=k, at=time.time())        # its own tell is no new start
    return out
