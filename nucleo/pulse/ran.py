"""The pulse's ONE dispatch point for what it runs, and its one record of it (operator rule 2026-12-11: maximum
observability of the pulse, nothing for an empty tick; T-pulse-one-waker; node 2.1933).

Everything a beat RUNS — a cron row fired, a reminder, «still on it», a return digest, owed notices pushed again, the
memory's sleep, a spark, later each sync and keepalive moved here — is called through `run`, which times it and
records ONE `pulse · ran` event: `what` ran, for `whom` (its row or owner), `why` (due, late, presence, cadence), its
`outcome` and `ms`. A beat that runs nothing calls nothing here: no event, no write. A run that turned out to do
nothing (`empty(result)` — nothing owed was pushed) records nothing either. The engine only captures; the Master shows.
"""
from __future__ import annotations

import inspect
import time

from loguru import logger


#: A due row that fires this long after its instant fired late (the engine was off, asleep or busy).
LATE_AFTER_S = 60.0


def late(fired_for, now: float) -> bool:
    return isinstance(fired_for, (int, float)) and now - fired_for > LATE_AFTER_S


def outcome(result) -> str:
    """What a run's result says, short: a ledger state (`spoken`, `owed`, `dropped`…), ok / failed, or what it is."""
    if isinstance(result, dict):
        if result.get("state"):
            return str(result["state"])[:40]
        if "ok" in result:
            return "ok" if result.get("ok") else "failed"     # a code, never the error's words
        return "ok"
    if isinstance(result, bool):
        return "ok" if result else "nothing"
    if isinstance(result, (int, str)):
        return str(result)[:40] or "nothing"
    return "ok" if result is not None else "nothing"


def record(what: str, whom: str, why: str, result_outcome: str, ms: int, **fields) -> None:
    """THE emitter: one `pulse · ran` row. Never raises: a record never stops the beat."""
    try:
        from voice.observer import emit
        emit("pulse", "ran", role="system", text=f"{what} · {whom}"[:200],
             extra={"what": what, "whom": str(whom or "")[:120], "why": why, "outcome": result_outcome, "ms": ms,
                    **{k: v for k, v in fields.items() if isinstance(v, (str, int, float, bool))}})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"pulse: «{what}» ran unrecorded ({e!r})")


async def run(what: str, whom: str, why: str, call, *, empty=None, fields_of=None, **fields):
    """Run `call` (a coroutine, or a function returning a value or a coroutine) and record it once; return its
    result. `empty(result)` true: it did nothing, nothing recorded. `fields_of(result)` adds the counts it reports
    (never words). An exception is recorded `error` and raised."""
    t0 = time.monotonic()
    try:
        res = call() if callable(call) else call
        if inspect.isawaitable(res):
            res = await res
    except Exception as e:
        record(what, whom, why, f"error: {type(e).__name__}", round((time.monotonic() - t0) * 1000), **fields)
        raise
    if empty is None or not empty(res):
        more = {}
        if fields_of is not None:
            try:
                more = {k: v for k, v in (fields_of(res) or {}).items() if v is not None}
            except Exception as e:  # noqa: BLE001 — the counts are extra; the record stands without them
                logger.debug(f"pulse: «{what}» counts unreadable ({e!r})")
        record(what, whom, why, outcome(res), round((time.monotonic() - t0) * 1000), **{**more, **fields})
    return res
