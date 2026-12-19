"""nucleo/circuit/answer_claim.py — ONE durable claim of an answer per question (V2-979 step 5).

The claim lives on the question's row, in the task store (`answer:<ask_id>`), and moves only by atomic transitions:
none → ACCEPTED (by <channel, entry id, claim id>) → STARTED (the reservation of the retained act's effect, written BEFORE it
runs) → DONE. The button, the voice and a second process race for the same row: one moves it, every other caller
reads «already answered» with its holder. A boot finds what a restart cut (`reconcile`): ACCEPTED ran nothing and is
released; STARTED has no receipt — UNKNOWN, told once, never run again blind. Each stage leaves its own receipt (its
time, its holder) on the claim and its own trace line, so «accepted» is never read as «done» (`stage`).

Every move is ONE compare-and-set on what its caller observed: the claim's revision (`rev`, one per write, so a DONE of
an earlier generation is taken over once, never over the next one; a released claim stays on the row, so its revision
never restarts) and its holder (`by.id`) — only the holder moves or releases its claim; the boot's reconcile is the
holder of what a restart cut. A reservation is checked again once written: a question that stopped standing between
the check and the write runs nothing. A store that fails is not a lost race:
`claim` says ERROR, nothing runs, and he is never told his answer was already given.
"""
from __future__ import annotations

import contextvars
import time

from loguru import logger

PREFIX = "answer:"
ACCEPTED, STARTED, DONE, UNKNOWN = "accepted", "started", "done", "unknown"
#: Open again to its next answer — kept on the row, never deleted: its revision only grows, so no later write can
#: bring the claim back to a revision a caller already read.
RELEASED = "released"
#: Why the act a claim holds may NOT run now — the question moved between his answer and its execution.
CHANGED, GONE = "changed", "gone"
#: The store failed: no answer was taken and none was lost to another caller.
ERROR = "error"
#: The claim this answer holds, in its own task: what `start` reserves under (set by `claim` for its winner).
_MINE: contextvars.ContextVar[str] = contextvars.ContextVar("answer_claim_mine", default="")


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


def _slot(ask_id: str) -> str:
    return PREFIX + str(ask_id)


def _emit(stage: str, uid: str, ask_id: str, claim: dict) -> None:
    try:
        from voice.observer import emit
        emit("task", f"answer {stage}", text=str(ask_id), role="system",
             extra={"cat": "answer_claim", "task_id": uid, "ask_id": str(ask_id), "stage": stage,
                    "by": claim.get("by") or {}, "receipt": (claim.get("receipts") or {}).get(stage)})
    except Exception as e:  # noqa: BLE001 — the trace line is lost, the claim stands
        logger.debug(f"answer_claim: not traced — {e!r}")


def held(uid: str, ask_id: str) -> dict:
    """The claim on question `ask_id` of row `uid`, {} when none."""
    got = _store().artifact_get(str(uid), _slot(ask_id))
    return got if isinstance(got, dict) else {}


def holder(c: dict) -> str:
    """The id of the caller that holds claim `c` ("" for none)."""
    return str((c.get("by") or {}).get("id") or "")


def claim(uid: str, ask_id: str, *, channel: str, entry: str | None = None) -> tuple[bool | None, dict]:
    """Take the ONE answer of question `ask_id`: (True, claim) for the caller that moved it, (False, holder's claim)
    for every other, (None, {}) when the store failed or no holder can be read — never «already answered» without one.
    `entry`: the IDENTITY of the entry that answers (by default its turn's trace), never its words. A DONE claim of an earlier
    question under a reused id is spent: taken over by compare-and-set on its revision, so two callers that both read
    it cannot both take the new generation."""
    from nucleo import runtime_ids
    from nucleo.circuit import asker
    entry = _entry_id() if entry is None else str(entry)
    mine = {"state": ACCEPTED, "by": {"channel": str(channel), "entry": entry, "id": runtime_ids.request_token()},
            "asked": asker.artefact(uid).get("created"), "rev": 0, "receipts": {ACCEPTED: time.time()}}
    old = held(uid, ask_id)
    if not old:
        moved = _store().artifact_move(str(uid), _slot(ask_id), mine)
    elif old.get("state") == RELEASED or (old.get("state") == DONE and old.get("asked") != mine["asked"]):
        mine["rev"] = int(old.get("rev") or 0) + 1      # the next generation: over exactly what was read
        moved = _store().artifact_move(str(uid), _slot(ask_id), mine, expect={
            "$.state": old["state"], "$.rev": int(old.get("rev") or 0), "$.by.id": holder(old)})
    else:
        moved = False
    if moved:
        _MINE.set(holder(mine))
        _emit(ACCEPTED, uid, ask_id, mine)
        return True, mine
    other = held(uid, ask_id) if moved is False else {}
    return (False, other) if holder(other) else (None, {})


def _entry_id() -> str:
    """The entry that answers, by its identity — its turn's trace — never its words (they never reach a record)."""
    try:
        from voice import trace
        return str(trace.current() or "")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"answer_claim: no entry id — {e!r}")
        return ""


def settle(uid: str, ask_id: str, by: str, took, state: str = "") -> None:
    """The answer door's last word on the claim `by` holds, from what its door returned (`took`): consumed nothing
    (False) → released, even reserved; still ACCEPTED and cut (None) or asked again → released; taken → DONE with the
    question's `state`; reserved and cut → UNKNOWN, never run again blind."""
    if took is False:
        release(uid, ask_id, by=by, ran_nothing=True)
    elif stage(ask_id, uid) == ACCEPTED and (took is None or open_again(uid, ask_id)):
        release(uid, ask_id, by=by)
    elif took:
        done(uid, ask_id, state, by=by)
    else:
        unknown(uid, ask_id, by=by)


def _to(uid: str, ask_id: str, frm: tuple, state: str, by: str, **extra) -> bool | None:
    """Move the claim of `by` from one of `frm` to `state`, by compare-and-set on its revision and its holder."""
    c = held(uid, ask_id)
    if c.get("state") not in frm or not by or holder(c) != by:
        return False
    rev = int(c.get("rev") or 0)
    c.update(extra, state=state, rev=rev + 1, receipts={**(c.get("receipts") or {}), state: time.time()})
    moved = _store().artifact_move(str(uid), _slot(ask_id), c,
                                   expect={"$.state": frm, "$.rev": rev, "$.by.id": by})
    if moved:
        _emit(state, uid, ask_id, c)
    return moved


def stands(uid: str, ask_id: str, act: dict | None = None) -> str:
    """"" when the act claim `ask_id` holds may run NOW: its question is still the row's, the row still waits on it
    (not cancelled, not past its deadline), and the act — on the row and the one about to run (`act`) — is the act it
    asked (`consent_ask.same_act`: its card, action, declared fields, count). Else why not."""
    from nucleo.circuit import asker, ledger
    from nucleo.request import consent_ask
    row = _store().task_get(str(uid)) or {}
    if not row or row.get("ask_id") != ask_id or row.get("state") != "waiting":
        return GONE                                     # a row that is not there (or unreadable) authorises nothing
    if row.get("waiting_for") == ledger.USER_ANSWER and row.get("deadline") and time.time() > float(row["deadline"]):
        return GONE
    art = asker.artefact(uid)
    asked = art.get("as_asked")
    moved = asked is not None and any(now is not None and not consent_ask.same_act(asked, now)
                                      for now in (art.get("retained"), act))
    return CHANGED if moved else ""


def start(uid: str, ask_id: str, act: dict | None = None, *, by: str = "") -> str:
    """The reservation of the act's effect, right before it runs: "" for the one caller that may run it — the holder
    of its claim (`by`, else this answer's own, `_MINE`) — else why not (`stands`, the claim no longer ACCEPTED or
    another's: GONE; the store failed: ERROR). Nothing reserved when it may not run."""
    why = stands(uid, ask_id, act)
    if why:
        return why
    by = by or _MINE.get()
    moved = _to(uid, ask_id, (ACCEPTED,), STARTED, by)
    if not moved:
        return ERROR if moved is None else GONE
    why = stands(uid, ask_id, act)                      # again, once reserved: nothing slips between check and write
    if why:
        _to(uid, ask_id, (STARTED,), RELEASED, by)
    return why


def done(uid: str, ask_id: str, outcome: str = "", *, by: str) -> bool | None:
    """The answer is spent: what it ran (or that it ran nothing) is its receipt."""
    return _to(uid, ask_id, (ACCEPTED, STARTED), DONE, by, outcome=str(outcome))


def release(uid: str, ask_id: str, *, by: str, ran_nothing: bool = False) -> bool | None:
    """Nothing was consumed (his words decided nothing): the question is open to its next answer. Only its holder
    (`by`) releases it; a reserved claim only when its door SAYS nothing ran (`ran_nothing`)."""
    return _to(uid, ask_id, (ACCEPTED, STARTED) if ran_nothing else (ACCEPTED,), RELEASED, by)


def open_again(uid: str, ask_id: str) -> bool:
    """The same question waits again under its id (a moved act its row asked again): his answer consumed nothing."""
    from nucleo.circuit import asker
    art = asker.artefact(uid)
    return str(art.get("ask_id") or "") == str(ask_id) and art.get("state") in (None, "pending")


def unknown(uid: str, ask_id: str, *, by: str) -> bool | None:
    """Reserved and cut with no receipt: whether it ran is not known. Never run again."""
    return _to(uid, ask_id, (STARTED,), UNKNOWN, by)


def stage(ask_id: str, uid: str = "") -> str:
    """How far his answer to `ask_id` went: accepted | started | done | unknown, "" when none was taken. What the
    turn reads before saying it ran: accepted is not done."""
    if uid:
        got = held(uid, ask_id)
    else:
        got = next((p for _t, s, p in _store().artifacts_named(_slot(ask_id)) if s == _slot(ask_id)), {})
    state = str((got or {}).get("state") or "")
    return "" if state == RELEASED else state


def reconcile() -> list[tuple[str, str, str]]:
    """At boot, BEFORE any answer is taken again: every claim a restart cut. ACCEPTED ran nothing → released;
    STARTED has no receipt → UNKNOWN, told once, never repeated blind. Returns (row, ask_id, what it became)."""
    out = []
    for uid, slot, c in _store().artifacts_named(PREFIX):
        ask_id = slot[len(PREFIX):]
        if c.get("state") == ACCEPTED and release(uid, ask_id, by=holder(c)):    # the boot holds what a restart cut
            out.append((uid, ask_id, "released"))
        elif c.get("state") == STARTED and unknown(uid, ask_id, by=holder(c)):
            out.append((uid, ask_id, UNKNOWN))
            _tell_unknown(uid, ask_id)
    return out


def _tell_unknown(uid: str, ask_id: str) -> None:
    try:
        import asyncio

        from i18n import langs
        from nucleo.circuit import asker
        from nucleo.pulse import notices
        from nucleo.circuit import waits
        art = asker.artefact(uid)
        if art.get("state") == waits.APPROVED and art.get("result") is None:
            return                   # the boot asks it again, saying it could not be confirmed (`waits.again_if_cut`)
        what = str((art.get("retained") or {}).get("action") or "")
        tpl = str(getattr(langs.current_language(), "effect_unknown", "") or "")
        if not tpl:
            return
        coro = notices.notify("zaelar", tpl.format(what=what), key=f"answer_unknown:{ask_id}", kind="info", push_=False)
        try:
            asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            logger.warning(f"answer_claim: {ask_id} is unknown and no loop could tell him")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"answer_claim: the unknown outcome of {ask_id} was not told — {e!r}")
