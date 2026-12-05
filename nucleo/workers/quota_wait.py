"""nucleo/workers/quota_wait.py — the worker chain ASLEEP: say it, park the errand, resume it at the reset.

Measured on the use-case rounds of 2026-10-11 (14:14 onwards, z.ai coding plan out of quota and DeepSeek
answering 402): with every tier in cooldown the dispatcher already refused to spawn (V2-314), and yet

  · the turn that escalated came back mute and OUR holding line said «Still on it; I'll let you know as soon
    as I have it» / «Sigue en marcha» — about an errand that was refused before it was born (seven rounds,
    `weekend-motor-events__us` 19:30, `search-rent-apartment__es` 20:19, `search-buy-surfboard__us` 20:11…);
  · «avísame cuando se reabra» got «Done.» / «Te avisaré justo a las 21:11» with `scheduled_jobs` EMPTY: the
    reset hour was KNOWN (the cooldown store has it) and nothing was set to act on it.

So the three halves live here, in one place both channels read:

  · `asleep_line()` — what a holding/mute backstop says instead of claiming work while the chain sleeps;
  · `park()` — a refused or quota-killed errand's ROW waits for the quota (`waiting · quota`,
    its hour the reset's), and its summary says so — a promise with its own row behind it, never a job beside it;
  · `resume()` — the pulse's hook when that hour comes: the quota is back → say so and resume the SAME row by id;
    still asleep → the row waits again for the new hour.

Fail-open everywhere: a broken read here means «not asleep», which is the behaviour before this module.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

from loguru import logger

#: How long a turn's own asleep sentence counts as «already said» for the dispatcher's note (one turn).
SAID_WINDOW_S = 90.0
#: The row is resumed this long after the reset instant, so the cooldown has really lapsed.
FIRE_MARGIN_S = 60.0

_SAID = {"at": 0.0}


def _lang():
    from i18n import langs as _lg
    return _lg.current_language()


def asleep_until() -> float:
    """Epoch at which the worker chain wakes, or 0.0 when a tier is available (or it cannot be read)."""
    try:
        from nucleo.workers import providers as _prov
        return float(_prov.exhausted_until() or 0.0)
    except Exception as e:  # noqa: BLE001 — fail-open: unreadable means «not asleep», the old behaviour
        logger.debug(f"quota_wait: chain state unreadable ({type(e).__name__})")
        return 0.0


def hour(until: float) -> str:
    return time.strftime("%H:%M", time.localtime(until))


def asleep_line(window=None, lang=None) -> str:
    """The sentence a backstop says while the chain sleeps, or "" when work can start. Never the same one twice
    in a row (the judge marked the word-for-word repeat), and it stamps itself so the dispatcher's note for the
    same refusal does not say it a second time."""
    until = asleep_until()
    if not until:
        return ""
    try:
        lang = lang or _lang()
        first = lang.worker_chain_asleep.format(hour=hour(until))
        again = lang.worker_chain_asleep_again.format(hour=hour(until))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"quota_wait: no asleep wording ({type(e).__name__})")
        return ""
    said = [str((m or {}).get("content") or "").strip() for m in (window or [])
            if (m or {}).get("role") == "assistant"]
    _SAID["at"] = time.time()
    return again if (said and said[-1] == first) else first


def said_recently(now: float | None = None) -> bool:
    return ((now or time.time()) - _SAID["at"]) <= SAID_WINDOW_S


def _uid(context: dict | None) -> str:
    return str((context or {}).get("task_uid") or (context or {}).get("born_uid") or "")


def is_parked(uid: str) -> bool:
    """Does row `uid` wait for the quota?"""
    try:
        from nucleo.circuit import ledger
        row = ledger.store().task_get(str(uid or "")) if uid else None
        return bool(row) and row.get("state") == "waiting" and row.get("waiting_for") == ledger.QUOTA
    except Exception as e:  # noqa: BLE001
        logger.debug(f"quota_wait: row {uid} unreadable ({type(e).__name__})")
        return False


def park(goal: str, context: dict | None = None) -> float:
    """The errand's ROW waits for the chain's reset. Returns the reset epoch when the row waits (or already did),
    0.0 when it could not — chain awake, no row to wait on, or a write failure."""
    uid, until = _uid(context), asleep_until()
    if not uid or not until:
        return 0.0
    try:
        from nucleo import queue
        from nucleo.circuit import ledger, progress
        row = ledger.store().task_get(uid)
        if not row or not ledger.waiting(uid, ledger.QUOTA, quiet=True):   # nothing is spent: the task did not fail
            return 0.0
        if not queue.wrote(uid, "progress", deadline=int(until + FIRE_MARGIN_S)):
            ledger.store().task_patch(uid, deadline=int(until + FIRE_MARGIN_S))
        progress.changed(uid, "quota_wait", row)
        logger.info(f"quota_wait: «{str(goal or '')[:70]}» waits on row {uid} until {hour(until)}")
        return until
    except Exception as e:  # noqa: BLE001 — a failed park is the old ending, never a crash
        logger.warning(f"quota_wait: could not park row {uid}: {e}")
        return 0.0


def parked_summary(goal: str, context: dict | None, fallback: str) -> str:
    """The ending of an errand the chain refused or killed: parked → the sentence that promises the resume
    (backed by its row), otherwise `fallback` unchanged."""
    until = park(goal, context)
    if not until:
        return fallback
    try:
        return _lang().worker_chain_parked.format(hour=hour(until))
    except Exception:  # noqa: BLE001
        return fallback


async def tell(rec, deliver, *, settle_s: float = 1.5) -> None:
    """Deliver a refused errand's ending, shortened when the turn itself has just said the asleep sentence —
    one fact, said once. Waits `settle_s` so the turn that escalated gets to speak (and stamp) first."""
    import asyncio
    try:
        await asyncio.sleep(settle_s)
        until = asleep_until()
        if until and said_recently() and is_parked(getattr(rec, "uid", "") or ""):
            rec = SimpleNamespace(result_summary=_lang().worker_chain_parked_short.format(hour=hour(until)))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"quota_wait: tell kept the full ending ({type(e).__name__})")
    await deliver(rec)


def resume(row: dict) -> int:
    """The hour row `row` waited for has come (the pulse moved it back to `running`). Quota back → say so and resume
    the SAME row by id, on a new session (the one that ran out belongs to the provider that did); still asleep → the
    row waits again for the new hour. The new dispatch id, 0 when nothing was launched."""
    uid = str(row.get("id") or "")
    goal = str(row.get("goal") or row.get("title") or "")
    if asleep_until():
        park(goal, {"task_uid": uid})
        return 0
    from nucleo.cli import worker_api_resume as _res
    tid = _res.resume_soon(uid, {}, src="quota_resume", fresh=True)
    if tid:
        try:
            import asyncio
            from nucleo.pulse import notices
            asyncio.ensure_future(notices.notify("zaelar", _lang().worker_chain_resumed.format(goal=goal[:70]),
                                                 key=f"quota:{uid}:{int(row.get('deadline') or 0)}", kind="done"))
        except Exception as e:  # noqa: BLE001 — the row is resumed; only its one line is lost
            logger.debug(f"quota_wait: resume not said ({type(e).__name__})")
    return tid
