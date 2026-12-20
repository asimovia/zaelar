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


def refused(row: dict) -> bool:
    """A cancelled commission he withdrew, including rows predating the ending code."""
    if row.get("state") != "cancelled" or row.get("owner") != "worker":
        return False
    from nucleo.circuit import asker, declined
    uid = str(row["id"])
    reason = of(uid).get("why")
    if reason == "send_refused":
        return True
    if reason and reason != "said_no":
        return False
    ask, no = asker.artefact(uid), declined(uid)
    if ask.get("refused_send"):
        return True
    from nucleo.workers.prompts.playbook import MESSAGE
    if "send" not in no:
        return bool(row.get("playbook") == MESSAGE and (no or reason or ask.get("refused_goal")))
    return bool(no["send"] and (reason or ask.get("refused_goal")))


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


#: V2-968 C9 — the cause a worker cannot outlive: the account's energy ran out under it.
OUT_OF_ENERGY = "out_of_energy"


def note_cut(rec, text) -> None:
    """An answer the worker got (a step's result, its own result, an error) carried the gateway's energy refusal
    (`energy.limits.refused`): the record keeps that cause, whatever the worker made of it afterwards. Never raises."""
    try:
        from nucleo.energy import limits
        if not getattr(rec, "cut", "") and limits.refused(text):
            rec.cut = OUT_OF_ENERGY
    except Exception as e:  # noqa: BLE001 — unread: the ending is judged as before
        logger.debug(f"circuit: refusal unread — {e!r}")


def cut(rec) -> str:
    """Why a worker was CUT rather than finished: the refusal its record kept (`note_cut`) — even when it ended
    «ok», having put the refusal in words —; failing that, an ending NOT ok of no other class while the account's
    energy is out (`energy.limits.exhausted`); "" otherwise. A cut errand did not finish: it is never judged by its
    end state (one already true is not its doing) nor said as a provider's fault (audit 2026-12-13: «cumplido y
    comprobado» and «un fallo del proveedor» for one cut)."""
    if getattr(rec, "cut", ""):
        return str(rec.cut)
    if bool(getattr(rec, "ok", True)) or str(getattr(rec, "error_class", "") or "") not in ("", "credit"):
        return ""
    try:
        from nucleo.energy import limits
        return OUT_OF_ENERGY if limits.exhausted() else ""
    except Exception as e:  # noqa: BLE001 — unread: the ending is judged as before
        logger.debug(f"circuit: energy state unread — {e!r}")
        return ""


def cut_line(rec) -> str:
    """What he hears of a cut: the energy's own line (`energy.limits.spoken_line`, by the stop's cause), then what its
    acts did before it — their receipts' sentence, never the worker's last words."""
    from nucleo.energy import limits
    from nucleo.workers import spoken_delivery
    cause = limits.spoken_line((limits.exhausted() or {}).get("reason"))
    return " ".join(x for x in (cause, spoken_delivery.told(str(getattr(rec, "uid", "") or ""))) if x)


def cut_ending(rec, why: str, entry):
    """A cut's record: `cannot` with its cause (kept on the row, `ending_why`) and its line; its spec `entry` back, for
    `circuit._close` — the one writer of a worker's ending (CRIT-T2f) — to close."""
    from nucleo import circuit
    rec.result_summary, rec.verdict, rec.ending_why = cut_line(rec), "cannot", why
    circuit._emit(rec, "cannot", missing=_verdict.REASONS[why])
    return entry


def relaunch_brief(goal: str, missing: str) -> str:
    return (f"{goal}\n\n[HARNESS] This was left NOT done and is what must be finished: {missing}. "
            f"The rest is already done: do not repeat it.")


def words(key: str) -> str:
    """A line HE hears, in his language (the `voice` pack), never a sentence written in the core."""
    from i18n import langs
    return str(langs.words(key, default="") or "")


def outcome(rec) -> str:
    """Keep the original report on the session. A public result must also reflect the check."""
    if getattr(rec, "verdict", "") == "unverifiable" and getattr(rec, "ok", False):
        return words("circuit.unverifiable")
    return str(getattr(rec, "result_summary", "") or "")
