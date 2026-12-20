"""nucleo/circuit/answer_claim.py — his answer is a STATE of its own question (V2-979 step 5).

The ONE authority is the question's artefact (`asker.ASK_SLOT`): `gen` (minted when asked), `rev` (grows on EVERY
write) and `claim` (none → ACCEPTED by <channel, entry, id, process> → STARTED, reserved BEFORE the act runs → DONE |
UNKNOWN; released → none). Every write is ONE compare-and-set on the `gen` and `rev` read (`tasks_store.artifact_move`);
taking and reserving also need, in the same statement, the row still waiting on it within its deadline. Only the
holder moves its claim or marks the question answered (`write` = `asker.keep`). A generation replaced while its effect
ran or is unknown is filed first, in the same transaction. A failed store runs nothing and is never «already
answered». `reconcile` settles only an EARLIER boot's claims, and only while this process holds the one-engine lock.
"""
from __future__ import annotations

import time

from loguru import logger

ACCEPTED, STARTED, DONE, UNKNOWN = "accepted", "started", "done", "unknown"
CHANGED, GONE, ERROR = "changed", "gone", "error"   # why its act may not run now; the store failed
GENS_SLOT = "ask_gens"                              # a replaced generation whose effect ran or is unknown, by `gen`

class Reserved(dict):
    """The dispatcher's copy. Its explicit holder never travels in the persisted question or a context variable."""
    def __init__(self, entry: dict, by: str):
        super().__init__(entry)
        self.by = by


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


def _move(uid: str, art: dict, claim: dict, *, waits: bool = False, fields: dict | None = None,
          archive: tuple | None = None) -> bool | None:
    """ONE compare-and-set of the question: its claim (and `fields`) over exactly the generation and revision read."""
    new = {**art, **(fields or {}), "claim": claim, "rev": int(art.get("rev") or 0) + 1}
    moved = _store().artifact_move(str(uid), _slot(), new, expect=_expected(art), archive=archive,
                                   waits_on=(str(art.get("ask_id") or ""), time.time()) if waits else None)
    if moved:
        art.clear()
        art.update(new)
    return moved


def claim(uid: str, ask_id: str, *, channel: str, entry: str | None = None) -> tuple[bool | None, dict]:
    """Take the ONE answer of `ask_id`: (True, claim) for the caller that moved it, (False, holder's claim) when the
    SAME generation was taken, (None, {}) when the store failed or the question is not the row's or no longer waits."""
    from nucleo.runtime_ids import process_token
    art = _read(uid)
    if str(art.get("ask_id") or "") != str(ask_id):
        return None, {}
    gen = art.get("gen")
    if (art.get("claim") or {}).get("state"):
        return False, dict(art["claim"])
    entry = _entry_id() if entry is None else str(entry)
    mine = {"state": ACCEPTED, "by": {"channel": str(channel), "entry": entry, "id": token(), "process": process_token()},
            "receipts": {ACCEPTED: time.time()}}
    # A pre-generation question gains its identity only if this claim wins on the original row.
    upgrade = None if gen else {"gen": token(), "as_asked": dict(art.get("as_asked", art.get("retained")) or {})}
    if moved := _move(uid, art, mine, waits=True, fields=upgrade):
        _emit(ACCEPTED, uid, art)
        return True, mine
    now = _read(uid) if moved is False else {}          # taken by another (whom), else released, replaced, not waiting
    return (False, dict(now["claim"])) if now.get("gen") == gen and holder(now.get("claim") or {}) else (None, {})


def claim_observed(uid: str, aid: str, source: dict) -> tuple[bool | None, dict]:
    """Bind the call to the question it saw. Only the winning move can give a legacy question its generation."""
    current = _read(uid)
    if not aid or source.get("ask_id") != aid or any(
            current.get(k) != source.get(k) for k in ("ask_id", "gen", "rev", "retained")):
        return None, {}
    won, c = claim(uid, aid, channel="call")
    if not won:
        return won, c
    art, by = _read(uid), holder(c)
    if (art.get("ask_id") == aid and art.get("gen") and art.get("rev") == int(source.get("rev") or 0) + 1
            and by and art.get("claim") == c and art.get("retained") == source.get("retained")
            and (not source.get("gen") or art["gen"] == source["gen"])):
        return True, art
    release(uid, aid, by=by)
    return None, {}


def _expected(art: dict) -> dict:
    c = art.get("claim") or {}
    return {"$.ask_id": art.get("ask_id"), "$.gen": art.get("gen"), "$.rev": art.get("rev"), "$.claim.state": c.get("state"),
            "$.claim.by.id": (c.get("by") or {}).get("id"), "$.state": art.get("state")}


def _entry_id() -> str:
    try:                         # the entry that answers, by its identity (its turn's trace), never its words
        return str(__import__("voice.trace", fromlist=["x"]).current() or "")
    except Exception as e:  # noqa: BLE001
        return logger.debug(f"answer_claim: no entry id — {e!r}") or ""


def _to(uid: str, ask_id: str, frm: tuple, state: str, by: str, *, waits: bool = False, checked: dict | None = None, **extra) -> bool | None:
    """Move the claim of `by` from one of `frm` to `state` ("" = released) — over the generation and revision read."""
    art = checked if checked is not None else _read(uid)
    c = dict(art.get("claim") or {})
    if str(art.get("ask_id") or "") != str(ask_id) or c.get("state") not in frm or not by or holder(c) != by:
        return False
    c.update(extra, state=state, receipts={**(c.get("receipts") or {}), state or "released": time.time()})
    if moved := _move(uid, art, c, waits=waits):
        _emit(state or "released", uid, art)
    return moved


def start(uid: str, ask_id: str, act: dict | None = None, *, by: str = "") -> str:
    """The reservation of the act's effect, right before it runs, by its holder (`by`): "" it runs; else
    CHANGED (not the act asked), GONE (the row no longer waits on it, past its deadline, or not this caller's) or
    ERROR. The row's check and the reservation are ONE statement."""
    from nucleo.request import consent_ask
    art = _read(uid)
    c = art.get("claim") or {}
    if str(art.get("ask_id") or "") != str(ask_id) or not by or holder(c) != by or c.get("state") != ACCEPTED:
        return GONE
    asked = art.get("as_asked")
    if asked is not None and any(now is not None and not consent_ask.same_act(asked, now)
                                 for now in (art.get("retained"), act)):
        return CHANGED
    moved = _to(uid, ask_id, (ACCEPTED,), STARTED, by, waits=True, checked=art)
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
    """A missing receipt after reservation can only mean unknown. Only an explicit non-dispatch releases it."""
    c = held(uid, ask_id)
    if holder(c) != by:
        _store().archive_receipt(uid, GENS_SLOT, by, DONE if took else UNKNOWN, {})
    elif c.get("state") == ACCEPTED:
        release(uid, ask_id, by=by)
    elif c.get("state") == STARTED:
        unknown(uid, ask_id, by=by)


def stage(ask_id: str, uid: str) -> str:
    """How far his answer went: accepted | started | done | unknown, "" when none was taken (accepted is not done)."""
    return str(held(uid, ask_id).get("state") or "")


def open_question(uid: str, prev: dict, entry: dict) -> bool:
    """Only ask creates a generation. Replacing a running act archives its own receipt slot atomically."""
    same = prev and entry["gen"] == prev.get("gen")
    entry.update(rev=int(prev.get("rev") or 0) + 1, claim=prev.get("claim", {}) if same else {})
    archive = None
    if not same and (prev.get("claim") or {}).get("state") in (STARTED, UNKNOWN):
        archive = GENS_SLOT, str(prev["gen"]), prev
    elif not same and prev.get("ask_id") and prev.get("state") == "answered" and prev.get("retained"):
        # A legacy answer may have no fingerprints. Replace its question only together with that one history key.
        from nucleo.circuit import asker
        saved = asker.answered(uid).get(prev["ask_id"]) or {}
        if "terms" not in saved:
            archive = _answer_archive(prev, saved)
    return _store().artifact_move(uid, _slot(), entry, expect=_expected(prev) if prev else None, archive=archive)


def record_veto(uid: str, entry: dict, no: dict) -> bool:
    """A refusal survives a lost answer archive, but cannot be written against a replacement question."""
    from nucleo.circuit import DECLINED_SLOT
    art = _read(uid)
    if any(entry.get(k) != art.get(k) for k in ("ask_id", "gen", "rev", "claim")):
        return False
    if not _move(uid, art, art["claim"], waits=True, archive=(DECLINED_SLOT, None, no)):
        return False
    entry["rev"] = art["rev"]
    return True


def _protected(entry: dict, cur: dict) -> bool:
    return (entry.get("state") != cur.get("state") and entry.get("state") != "closed"
            or any(entry.get(k) != cur.get(k) for k in ("answer", "result", "declined", "decision", "handed_gen")))


def write(uid: str, entry: dict, *, by: str = "", finish: str = "") -> bool | None:
    """Apply changes only against their source revision. Never promote a stale snapshot to a fresh question."""
    cur = _read(uid)
    if not cur or any(cur.get(k) != entry.get(k) for k in ("ask_id", "gen", "rev")):
        return False
    c = cur.get("claim") or {}
    if finish or _protected(entry, cur):
        if not by or by != holder(c) or c.get("state") not in (ACCEPTED, STARTED):
            return False
    changes = {k: v for k, v in entry.items() if k not in ("claim", "rev", "as_asked") and cur.get(k) != v}
    if finish:
        c = {**c, "state": finish, "receipts": {**c["receipts"], finish: time.time()}}
    archive = _answer_archive(entry) if finish and (entry.get("answer") or entry.get("retained")) else None
    moved = _move(uid, cur, c, waits=bool(finish == DONE and STARTED not in c["receipts"]), fields=changes, archive=archive)
    if moved:
        entry.update(cur)
        if finish:
            _emit(finish, uid, cur)
    return moved


def _answer_archive(entry: dict, saved: dict | None = None) -> tuple:
    """The question and its one history key commit together under the same generation check."""
    from nucleo.circuit import asker, ask_trace
    answer = {"question": str(entry.get("question") or ""), "answer": str(entry.get("answer") or "").strip(),
              "at": entry.get("answered_at") or time.time(), "decides": str(entry.get("decides") or ""),
              "declined": bool(entry.get("declined")), "changes": bool(entry.get("changes"))}
    return asker.ANSWERED_SLOT, entry["ask_id"], {**answer, **(saved or {}), **ask_trace.retained_decision(entry)}


def reconcile() -> list[tuple[str, str, str]]:
    """At boot, while this process holds the one-engine lock (a boot beside a live one settles nothing): the claims an
    EARLIER boot left. ACCEPTED ran nothing → released; STARTED → UNKNOWN, told once, never run again blind."""
    from nucleo import one_engine
    from nucleo.runtime_ids import process_token
    if not one_engine.owns_lock():
        return []
    out = []
    for uid, art in _store().artifacts_in(_slot()):
        c, ask_id = art.get("claim") or {}, str(art.get("ask_id") or "")
        if (c.get("by") or {}).get("process") == process_token():
            continue
        if c.get("state") == ACCEPTED and _to(uid, ask_id, (ACCEPTED,), "", holder(c)):
            out.append((uid, ask_id, "released"))
        elif c.get("state") == STARTED and _to(uid, ask_id, (STARTED,), UNKNOWN, holder(c)):
            out.append((uid, ask_id, UNKNOWN))
            _tell_unknown(uid, art)
    for uid, archive in _store().artifacts_in(GENS_SLOT):
        for art in archive.values():
            c = art.get("claim") or {}
            if c.get("state") == STARTED and c["by"].get("process") != process_token():
                if _store().archive_receipt(uid, GENS_SLOT, holder(c), UNKNOWN, {}):
                    out.append((uid, art["ask_id"], UNKNOWN))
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
