"""nucleo/circuit/answer_claim.py — his answer is a STATE of its own question (V2-979 step 5).

The ONE authority is the question's artefact (`asker.ASK_SLOT`): `gen` (minted when asked), `rev` (grows on EVERY
write) and `claim` (none → ACCEPTED by <channel, entry, id, boot> → STARTED, reserved BEFORE the act runs → DONE |
UNKNOWN; released → none). Every write is ONE compare-and-set on the `gen` and `rev` read (`tasks_store.artifact_move`);
taking and reserving also need, in the same statement, the row still waiting on it within its deadline. Only the
holder moves its claim or marks the question answered (`write` = `asker.keep`). A generation replaced while its effect
ran or is unknown is filed first, in the same transaction. A failed store runs nothing and is never «already
answered». `reconcile` settles only an EARLIER boot's claims, and only while this process holds the one-engine lock.
"""
from __future__ import annotations

import contextvars
import time

from loguru import logger

ACCEPTED, STARTED, DONE, UNKNOWN = "accepted", "started", "done", "unknown"
CHANGED, GONE, ERROR = "changed", "gone", "error"   # why its act may not run now; the store failed
GENS_SLOT = "ask_gens"                              # a replaced generation whose effect ran or is unknown, by `gen`
_ANSWERED = ("answered", "approved")
#: The claim this answer holds, in its own task (set by `claim` for its winner).
_MINE: contextvars.ContextVar[str] = contextvars.ContextVar("answer_claim_mine", default="")


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


def _slot() -> str:
    return __import__("nucleo.circuit.asker", fromlist=["x"]).ASK_SLOT


def _read(uid: str) -> dict:
    return got if isinstance(got := _store().artifact_get(str(uid), _slot()), dict) else {}


def token() -> str:
    return __import__("nucleo.runtime_ids", fromlist=["x"]).request_token()   # a generation's id: never a clock


def _emit(stage: str, uid: str, art: dict) -> None:
    c = art.get("claim") or {}
    try:                                                # the trace line may be lost; the claim stands
        aid = str(art.get("ask_id") or "")
        __import__("voice.observer", fromlist=["x"]).emit("task", f"answer {stage}", text=aid, role="system", extra={
            "cat": "answer_claim", "task_id": uid, "ask_id": aid, "stage": stage, "gen": art.get("gen"),
            "by": c.get("by") or {}, "receipt": (c.get("receipts") or {}).get(stage)})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"answer_claim: not traced — {e!r}")


def held(uid: str, ask_id: str) -> dict:
    """The claim on question `ask_id` of row `uid`, {} when none (or another question is the row's)."""
    art = _read(uid)
    return dict(art.get("claim") or {}) if str(art.get("ask_id") or "") == str(ask_id) else {}


def holder(c: dict) -> str:   # who holds claim `c`: "" for none, a released one included
    return str((c.get("by") or {}).get("id") or "") if c.get("state") else ""


def _move(uid: str, art: dict, claim: dict, *, waits: bool = False, **fields) -> bool | None:
    """ONE compare-and-set of the question: its claim (and `fields`) over exactly the generation and revision read."""
    new = {**art, **fields, "claim": claim, "rev": int(art.get("rev") or 0) + 1}
    moved = _store().artifact_move(str(uid), _slot(), new, expect={"$.gen": art.get("gen"), "$.rev": art.get("rev")},
                                   waits_on=(str(art.get("ask_id") or ""), time.time()) if waits else None)
    if moved:
        art.clear()
        art.update(new)
    return moved


def claim(uid: str, ask_id: str, *, channel: str, entry: str | None = None) -> tuple[bool | None, dict]:
    """Take the ONE answer of `ask_id`: (True, claim) for the caller that moved it, (False, holder's claim) when the
    SAME generation was taken, (None, {}) when the store failed or the question is not the row's or no longer waits."""
    from nucleo.runtime_ids import boot_id
    art = _read(uid)
    if str(art.get("ask_id") or "") != str(ask_id):
        return None, {}
    gen = art.get("gen")
    if (art.get("claim") or {}).get("state"):
        return False, dict(art["claim"])
    entry = _entry_id() if entry is None else str(entry)
    mine = {"state": ACCEPTED, "by": {"channel": str(channel), "entry": entry, "id": token(), "boot": boot_id()},
            "receipts": {ACCEPTED: time.time()}}
    if moved := _move(uid, art, mine, waits=True):
        _MINE.set(holder(mine))
        _emit(ACCEPTED, uid, art)
        return True, mine
    now = _read(uid) if moved is False else {}          # taken by another (whom), else released, replaced, not waiting
    return (False, dict(now["claim"])) if now.get("gen") == gen and holder(now.get("claim") or {}) else (None, {})


def once(uid: str, ask_id: str, *, channel: str = "call") -> bool:
    """May THIS caller consume question `ask_id` now? True when this answer already holds its claim (`_MINE`), or
    takes it now; False for every other caller — the one consumption every door of an answer passes."""
    c = held(uid, ask_id)
    if c and holder(c) == _MINE.get() and c.get("state") in (ACCEPTED, STARTED):
        return True
    return claim(uid, ask_id, channel=channel)[0] is True


def _entry_id() -> str:
    try:                         # the entry that answers, by its identity (its turn's trace), never its words
        return str(__import__("voice.trace", fromlist=["x"]).current() or "")
    except Exception as e:  # noqa: BLE001
        return logger.debug(f"answer_claim: no entry id — {e!r}") or ""


def _to(uid: str, ask_id: str, frm: tuple, state: str, by: str, *, waits: bool = False, **extra) -> bool | None:
    """Move the claim of `by` from one of `frm` to `state` ("" = released) — over the generation and revision read."""
    art = _read(uid)
    c = dict(art.get("claim") or {})
    if str(art.get("ask_id") or "") != str(ask_id) or c.get("state") not in frm or not by or holder(c) != by:
        return False
    c.update(extra, state=state, receipts={**(c.get("receipts") or {}), state or "released": time.time()})
    if moved := _move(uid, art, c, waits=waits):
        _emit(state or "released", uid, art)
    return moved


def start(uid: str, ask_id: str, act: dict | None = None, *, by: str = "") -> str:
    """The reservation of the act's effect, right before it runs, by its holder (`by`, else `_MINE`): "" it runs; else
    CHANGED (not the act asked), GONE (the row no longer waits on it, past its deadline, or not this caller's) or
    ERROR. The row's check and the reservation are ONE statement."""
    from nucleo.request import consent_ask
    art = _read(uid)
    if str(art.get("ask_id") or "") != str(ask_id):
        return GONE
    asked = art.get("as_asked")
    if asked is not None and any(now is not None and not consent_ask.same_act(asked, now)
                                 for now in (art.get("retained"), act)):
        return CHANGED
    moved = _to(uid, ask_id, (ACCEPTED,), STARTED, by or _MINE.get(), waits=True)
    return "" if moved else (ERROR if moved is None else GONE)


def done(uid: str, ask_id: str, outcome: str = "", *, by: str) -> bool | None:
    """The answer is spent: what it ran (or that it ran nothing) is its receipt."""
    return _to(uid, ask_id, (ACCEPTED, STARTED), DONE, by, outcome=str(outcome))


def release(uid: str, ask_id: str, *, by: str, ran_nothing: bool = False) -> bool | None:
    """Nothing consumed: open to its next answer; reserved only when its door SAYS nothing ran (`ran_nothing`)."""
    return _to(uid, ask_id, (ACCEPTED, STARTED) if ran_nothing else (ACCEPTED,), "", by)


def unknown(uid: str, ask_id: str, *, by: str) -> bool | None:
    """Reserved and cut, or its receipt lost: whether it ran is not known. Never run again blind."""
    return _to(uid, ask_id, (STARTED,), UNKNOWN, by)


def settle(uid: str, ask_id: str, by: str, took) -> None:
    """The answer door's last word, from what its door returned (`took`): nothing consumed (False), or still ACCEPTED
    and cut (None) or asked again → released; taken → DONE (unwritable after a reservation → UNKNOWN); reserved and
    cut → UNKNOWN."""
    st = stage(ask_id, uid)
    if took is False:
        release(uid, ask_id, by=by, ran_nothing=True)
    elif st == ACCEPTED and (took is None or (art := _read(uid)).get("state") in (None, "pending") and
                             str(art.get("ask_id") or "") == str(ask_id)):   # asked again under its id: nothing consumed
        release(uid, ask_id, by=by)
    elif took:
        if not done(uid, ask_id, by=by) and st == STARTED:
            unknown(uid, ask_id, by=by)
    else:
        unknown(uid, ask_id, by=by)


def stage(ask_id: str, uid: str) -> str:
    """How far his answer went: accepted | started | done | unknown, "" when none was taken (accepted is not done)."""
    return str(held(uid, ask_id).get("state") or "")


def write(uid: str, entry: dict) -> bool | None:
    """THE writer of a question (`asker.keep`), ONE compare-and-set: the same question (`ask_id`, `gen`) keeps its
    generation and claim, and only the claim's holder changes whether it is answered; another is a new generation, the
    one before filed first when its effect ran or is unknown. False: refused, or lost three times; None: store failed."""
    for _ in range(3):
        cur, new, archive = _read(uid), dict(entry), None
        c = cur.get("claim") or {}
        if cur and str(new.get("ask_id") or "") == str(cur.get("ask_id") or "") and new.get("gen", cur.get("gen")) == cur.get("gen"):
            new.update(gen=cur.get("gen"), claim=c)
            if (new.get("state") in _ANSWERED) != (cur.get("state") in _ANSWERED) and holder(c) != (_MINE.get() or None):
                return logger.warning(f"answer_claim: {uid} — only its claim's holder marks it answered") or False
        else:
            new.update(gen=new.get("gen") if new.get("gen") not in (None, "", cur.get("gen")) else token(), claim={})
            archive = (GENS_SLOT, str(cur.get("gen")), cur) if c.get("state") in (STARTED, UNKNOWN) else None
        new["rev"] = int(cur.get("rev") or 0) + 1
        moved = _store().artifact_move(str(uid), _slot(), new, archive=archive,
                                       expect={"$.gen": cur.get("gen"), "$.rev": cur.get("rev")} if cur else None)
        if moved is not False:                         # moved (True) or the store failed (None): no retry
            return moved and entry.update(gen=new["gen"], rev=new["rev"], claim=new["claim"]) is None
    return False


def reconcile() -> list[tuple[str, str, str]]:
    """At boot, while this process holds the one-engine lock (a boot beside a live one settles nothing): the claims an
    EARLIER boot left. ACCEPTED ran nothing → released; STARTED → UNKNOWN, told once, never run again blind."""
    from nucleo import one_engine
    from nucleo.runtime_ids import boot_id
    if one_engine._held is None:
        return []
    out = []
    for uid, art in _store().artifacts_in(_slot()):
        c, ask_id = art.get("claim") or {}, str(art.get("ask_id") or "")
        if (c.get("by") or {}).get("boot") == boot_id():
            continue
        if c.get("state") == ACCEPTED and _to(uid, ask_id, (ACCEPTED,), "", holder(c)):
            out.append((uid, ask_id, "released"))
        elif c.get("state") == STARTED and _to(uid, ask_id, (STARTED,), UNKNOWN, holder(c)):
            out.append((uid, ask_id, UNKNOWN))
            _tell_unknown(uid, art)
    return out


def _tell_unknown(uid: str, art: dict) -> None:
    try:
        import asyncio

        from i18n import langs
        from nucleo.circuit import waits
        from nucleo.pulse import notices
        tpl = str(getattr(langs.current_language(), "effect_unknown", "") or "")
        if not tpl or (art.get("state") == waits.APPROVED and art.get("result") is None):
            return                   # the boot asks that one again, saying it could not be confirmed (`waits.again_if_cut`)
        coro = notices.notify("zaelar", tpl.format(what=str((art.get("retained") or {}).get("action") or "")),
                              key=f"answer_unknown:{art.get('ask_id')}", kind="info", push_=False)
        try:
            asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            logger.warning(f"answer_claim: {art.get('ask_id')} is unknown and no loop could tell him")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"answer_claim: the unknown outcome of {art.get('ask_id')} was not told — {e!r}")
