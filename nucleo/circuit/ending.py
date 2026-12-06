"""The row's ENDING, kept beside it for every ending that is not `met` (INI-083 finding 4): how it ended
(`verdict`/`state`), who ended it (`by`, the queue's own senders), why as a CODE (`why`, a key of `verdict.REASONS`,
never a sentence) and each clause of its end state that does not hold, with what was observed (`verify.unmet`).

`circuit.settle` is its one writer; whoever is asked «what couldn't you do?» reads it here, whole. A row from before
this slot existed keeps none, and its reader falls back to its `outcome`."""
from __future__ import annotations

from loguru import logger

from nucleo.circuit import verdict as _verdict

ENDING = "ending"


def vetted(why: str, by: str) -> tuple[str, str]:
    """`why` and `by` inside their closed vocabularies; a word outside them is logged and kept as unsaid."""
    from nucleo import queue as _queue
    if (not why or why in _verdict.REASONS) and by in _queue.SENDERS:
        return why, by
    logger.warning(f"circuit: why={why!r} by={by!r} is outside the closed vocabularies — kept as unsaid")
    return (why if why in _verdict.REASONS else ""), (by if by in _queue.SENDERS else "owner")


def of(uid: str) -> dict:
    """The ending a row keeps, or {} — a row that ended met, or one from before this slot existed."""
    try:
        from nucleo.circuit import ledger as _ledger
        got = _ledger.store().artifact_get(str(uid or ""), ENDING) if uid else None
        return got if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        logger.debug(f"circuit: ending unreadable — {e!r}")
        return {}


def keep(uid: str, state: str, v, done_when, why: str, by: str, now: float) -> None:
    """The row's ending as data, for every ending but `met` and for any ending that says why; its clauses (of an
    ending that is not done) read off its end state NOW."""
    done = v is _verdict.MET or (v is None and state == "done")   # unverifiable rows are `done` too, and not met
    if done and not why:
        return
    try:
        from nucleo.circuit import ledger as _ledger, spec as _spec, verify as _verify
        dw = done_when if done_when else (_spec.of_task(uid) or {}).get("done_when")
        from nucleo.circuit import baseline as _baseline
        clauses = _verify.unmet(dw, now) if dw and not done and v is not _verdict.SKIPPED else []
        clauses = [{**c, **_baseline.left(c["clause"])} for c in clauses]     # what is left, by name (INI-083 D6)
        _ledger.store().artifact_put(uid, ENDING, {"verdict": v.name if v is not None else "", "state": state,
                                                   "by": by, "why": why, "clauses": clauses, "at": now})
    except Exception as e:  # noqa: BLE001 — the ending is still settled; only its reasons are not kept
        logger.debug(f"circuit: ending of {uid} not kept — {e!r}")


def relaunch_brief(goal: str, missing: str) -> str:
    return (f"{goal}\n\n[HARNESS] This was left NOT done and is what must be finished: {missing}. "
            f"The rest is already done: do not repeat it.")


def words(key: str) -> str:
    """A line HE hears, in his language (the `voice` pack), never a sentence written in the core."""
    from i18n import langs
    return str(langs.words(key, default="") or "")
