"""nucleo/circuit/answer_claim.py — ONE durable claim of an answer per question (V2-979 step 5).

The claim lives on the question's row, in the task store (`answer:<ask_id>`), and moves only by atomic transitions:
none → ACCEPTED (by <channel, entry>) → STARTED (the reservation of the retained act's effect, written BEFORE it
runs) → DONE. The button, the voice and a second process race for the same row: one moves it, every other caller
reads «already answered» with its holder. A boot finds what a restart cut (`reconcile`): ACCEPTED ran nothing and is
released; STARTED has no receipt — UNKNOWN, told once, never run again blind. Each stage leaves its own receipt (its
time, its holder) on the claim and its own trace line, so «accepted» is never read as «done» (`stage`).
"""
from __future__ import annotations

import time

from loguru import logger

PREFIX = "answer:"
ACCEPTED, STARTED, DONE, UNKNOWN = "accepted", "started", "done", "unknown"
#: Why the act a claim holds may NOT run now — the question moved between his answer and its execution.
CHANGED, GONE = "changed", "gone"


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


def claim(uid: str, ask_id: str, *, channel: str, entry: str = "") -> tuple[bool, dict]:
    """Take the ONE answer of question `ask_id`: (True, claim) for the caller that moved it, (False, holder's claim)
    for every other. It keeps the presentation it answers (`created`): a DONE claim of an earlier question under a
    reused id is spent, not held."""
    from nucleo.circuit import asker
    mine = {"state": ACCEPTED, "by": {"channel": str(channel), "entry": str(entry)},
            "asked": asker.artefact(uid).get("created"), "receipts": {ACCEPTED: time.time()}}
    old = held(uid, ask_id)
    spent = (DONE,) if old.get("state") == DONE and old.get("asked") != mine["asked"] else ()
    if _store().artifact_move(str(uid), _slot(ask_id), ("", *spent), mine):
        _emit(ACCEPTED, uid, ask_id, mine)
        return True, mine
    return False, held(uid, ask_id)


def _to(uid: str, ask_id: str, frm: tuple, state: str, **extra) -> bool:
    c = held(uid, ask_id)
    if c.get("state") not in frm:
        return False
    c.update(extra, state=state, receipts={**(c.get("receipts") or {}), state: time.time()})
    if not _store().artifact_move(str(uid), _slot(ask_id), frm, c):
        return False
    _emit(state, uid, ask_id, c)
    return True


def stands(uid: str, ask_id: str, act: dict | None = None) -> str:
    """"" when the act claim `ask_id` holds may run NOW: its question is still the row's, the row still waits on it
    (not cancelled, not past its deadline), and the act — on the row and the one about to run (`act`) — is the act it
    asked (`consent_ask.same_act`: its card, action, declared fields, count). Else why not."""
    from nucleo.circuit import asker, ledger
    from nucleo.request import consent_ask
    row = _store().task_get(str(uid)) or {}
    if row and (row.get("ask_id") != ask_id or row.get("state") != "waiting"):
        return GONE
    if row.get("waiting_for") == ledger.USER_ANSWER and row.get("deadline") and time.time() > float(row["deadline"]):
        return GONE
    art = asker.artefact(uid)
    asked = art.get("as_asked")
    moved = asked is not None and any(now is not None and not consent_ask.same_act(asked, now)
                                      for now in (art.get("retained"), act))
    return CHANGED if moved else ""


def start(uid: str, ask_id: str, act: dict | None = None) -> str:
    """The reservation of the act's effect, right before it runs: "" for the one caller that may run it, else why not
    (`stands`, or the claim no longer ACCEPTED). Nothing reserved when it may not run."""
    why = stands(uid, ask_id, act)
    if why:
        return why
    return "" if _to(uid, ask_id, (ACCEPTED,), STARTED) else GONE


def done(uid: str, ask_id: str, outcome: str = "") -> bool:
    """The answer is spent: what it ran (or that it ran nothing) is its receipt."""
    return _to(uid, ask_id, (ACCEPTED, STARTED), DONE, outcome=str(outcome))


def release(uid: str, ask_id: str, *, ran_nothing: bool = False) -> bool:
    """Nothing was consumed (his words decided nothing): the question is open to its next answer. A reserved claim is
    released only when its door SAYS nothing ran (`ran_nothing`)."""
    ok = _store().artifact_drop(str(uid), _slot(ask_id), (ACCEPTED, STARTED) if ran_nothing else (ACCEPTED,))
    if ok:
        _emit("released", uid, ask_id, {})
    return ok


def open_again(uid: str, ask_id: str) -> bool:
    """The same question waits again under its id (a moved act its row asked again): his answer consumed nothing."""
    from nucleo.circuit import asker
    art = asker.artefact(uid)
    return str(art.get("ask_id") or "") == str(ask_id) and art.get("state") in (None, "pending")


def unknown(uid: str, ask_id: str) -> bool:
    """Reserved and cut with no receipt: whether it ran is not known. Never run again."""
    return _to(uid, ask_id, (STARTED,), UNKNOWN)


def stage(ask_id: str, uid: str = "") -> str:
    """How far his answer to `ask_id` went: accepted | started | done | unknown, "" when none was taken. What the
    turn reads before saying it ran: accepted is not done."""
    if uid:
        return str(held(uid, ask_id).get("state") or "")
    got = [p for _t, s, p in _store().artifacts_named(_slot(ask_id)) if s == _slot(ask_id)]
    return str((got[0] if got else {}).get("state") or "")


def reconcile() -> list[tuple[str, str, str]]:
    """At boot, BEFORE any answer is taken again: every claim a restart cut. ACCEPTED ran nothing → released;
    STARTED has no receipt → UNKNOWN, told once, never repeated blind. Returns (row, ask_id, what it became)."""
    out = []
    for uid, slot, c in _store().artifacts_named(PREFIX):
        ask_id = slot[len(PREFIX):]
        if c.get("state") == ACCEPTED and release(uid, ask_id):
            out.append((uid, ask_id, "released"))
        elif c.get("state") == STARTED and unknown(uid, ask_id):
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
