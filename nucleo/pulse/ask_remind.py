"""The pulse REMINDS him of the question a worker waits on — it never asks one (T-pulse-tells-him §5, operator 2026-12-11).

The question is the worker's: it asked through the interface inside its playbook, and only its own run decides,
resumes or ends anything (CRIT-T2f). The pulse only re-tells the NEWEST open question, once per round, while an
interface session is open (`voice/screens.open_screens`, the one owner of presence): «you have not answered this —
do we go on?». The newest only, so the question he was told last never moves backwards (CRIT-C13, operator's yes
2026-12-11). Every interface closed: nothing — no push, nothing owed; the return digest tells it when he is back.

Rounds double from `style_policy.remind_after_s` (his rule; 0 = never): the reminder `k` of an ask is
`ask:<ask_id>:r<k>`, the ledger's key, so a round is said once whatever the beat or a restart.
"""
from __future__ import annotations

import math


def round_of(waited_s: float, after_s: float) -> int:
    """Which reminder is due after `waited_s` with no answer: 0 none yet, then 1 at `after_s`, 2 at twice, 3 at four times…"""
    if after_s <= 0 or waited_s < after_s:
        return 0
    return int(math.log2(waited_s / after_s)) + 1


def newest(asks: list[dict]) -> dict | None:
    """The newest open question he was already told once (a question never told is the relay's, not a reminder)."""
    told = [a for a in asks if a.get("said") and a.get("ask_id")]
    return max(told, key=lambda a: int(a.get("since") or 0)) if told else None


def due(asks: list[dict], now: float, after_s: float, open_: bool) -> tuple[dict, int] | None:
    """`(ask, round)` to re-tell now, or None: an interface open, the newest told question, past its round's time."""
    if not open_ or after_s <= 0 or (a := newest(asks)) is None:
        return None
    k = round_of(now - int(a.get("since") or now), after_s)
    return (a, k) if k else None


async def beat(now: float, say) -> dict | None:
    """Re-tell the newest open question if its round came (`notices.notify`, keyed per round: once). Painted or said,
    never pushed and never owed: a reminder nobody sees is worth nothing later."""
    from nucleo import style_policy
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import notices
    from voice import screens
    got = due(worker_api_asks.open_asks(), now, style_policy.remind_after_s(), bool(screens.open_screens()))
    if got is None:
        return None
    a, k = got
    line = say("worker_ask_reminder", question=str(a.get("question") or ""))
    return await notices.notify("zaelar", line, key=f"ask:{a['ask_id']}:r{k}", task_id=str(a.get("task_id") or ""),
                                detail={"ask_id": a["ask_id"]}, asks_=False, push_=False, ephemeral=True)
