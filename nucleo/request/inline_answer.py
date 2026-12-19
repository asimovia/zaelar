"""nucleo/request/inline_answer.py — his answer resumes the inline row that asked: the kept act re-runs, bound.

The second half of `nucleo/request/inline_ask` (split by concern, 2026-11-12 A5: the ask door stays there — the row
waits, the answering call is claimed —, the ANSWER's re-run lives here). `rerun` is the one door every bound or
screen answer to an inline row crosses (`worker_api_answer.answer`): a task matter, a notice, a
«for X or new?», a parked errand, a card's consent act, our own question about an act of a card (`answered_offer`), an
answer that needs composing about an act that leaves (`answered_task`), and the plain re-run of the kept act with the
answer bound into its slot through the card's own door.
"""
from __future__ import annotations

from nucleo.request import acts_of, base, note


def bound(retained: dict, text: str, choice: int | None) -> dict | None:
    """The retained payload with his answer in its slot: the candidate the verdict chose, else his text (a fact, or
    the screen's option). None when there is nothing to bind."""
    slot = str(retained.get("slot") or "")
    cands = list(retained.get("candidates") or [])
    payload = dict(retained.get("payload") or {})
    if not slot:
        return payload                           # ASK_CONSENT: the act as it was, on his yes
    if choice is not None and 0 <= int(choice) < len(cands):
        payload[slot] = cands[int(choice)]
    elif str(text or "").strip():
        payload[slot] = " ".join(str(text).split())
    else:
        return None
    return payload


async def rerun(uid: str, entry: dict, text: str, choice: int | None = None):
    from nucleo.request import inline_ask   # the ask door (its once-per-answer lock, its recent acts); imports this module last
    """Resume inline row `uid`: the retained act through the same door with the answer bound. The door's echo settles
    the row through `circuit.settle`; a door that asks again makes the SAME row wait on a new question."""
    from nucleo.circuit import ledger
    by = getattr(entry, "by", "")
    retained = entry.get("retained") or {}
    if retained.get("kind") == "matter":         # a task matter's question (V2-857 P0-2): his answer is on the row
        if inline_ask.take(uid, str(entry.get("ask_id") or ""), by=by):
            ledger.resumed(uid)                  # the turn that bound it reads the answer off the row and acts
        return {"ok": True, "row": uid, "answered": True}
    if retained.get("kind") == "notice":         # a scheduled notice's question (V2-878 §4): his answer ends it
        return __import__("nucleo.pulse.notice_ask", fromlist=["x"]).answered(uid, entry, text, choice, by=by)
    if retained.get("kind") == "start":          # a parked errand's question (V2-857 P0-1): its yes relaunches it
        from nucleo.dispatch import confirm as _dc
        return _dc.rerun_start(uid, entry, text, choice, by=by)
    from nucleo.request import consent_ask as _ca
    if retained.get("kind") in _ca.ACTS:         # a card's delete/restore, a cluster connect or send (phase 3)
        from nucleo.cli.worker_api_answer import decision
        said = decision(str(entry.get("question") or ""), text, choice, entry.get("options"))
        if said is None:                         # not a decision: the question stays open, the row waits
            return {"ok": False, "row": uid, "unclear": True}
        if not inline_ask.take(uid, str(entry.get("ask_id") or ""), by=by):
            return None
        yes = said == "yes"
        _decided(uid, entry, said, by)
        from nucleo import circuit
        if not yes:
            circuit.settle(row=uid, state="cancelled", by="him", why="not_confirmed")
            return {"ok": False, "row": uid}
        ledger.resumed(uid)
        res = await _ca.ACTS[str(retained["kind"])](retained)
        ok = bool(isinstance(res, dict) and res.get("ok", True))
        circuit.settle(row=uid, state="done" if ok else "failed", by="him", why="ran_on_yes" if ok else "failed_on_yes",
                       outcome=str((res if isinstance(res, dict) else {}).get("error") or ""))
        return {"ok": ok, "row": uid, "result": res}
    from nucleo.request import answered_task
    try:   # is this kept question about an act that leaves the machine? Read off the card's declared effects
        from widgets import effects
        card = base(retained.get("widget"))
        leaves = bool(card) and any(effects.leaves(card, a) for a in acts_of(retained))
    except Exception as e:  # noqa: BLE001
        note(e)
        leaves = False
    if leaves:
        # F2e, V2-931 — any answer about an act that LEAVES is its worker task on this row: the worker owns the send
        # and asks his one confirmation; nothing here re-runs a send inline.
        return {"ok": True, "worker": answered_task.start(uid, entry, text, choice, by=by), "row": uid}
    wid, action = str(retained.get("widget") or ""), str(retained.get("action") or "")
    if not inline_ask.take(uid, str(entry.get("ask_id") or entry.get("corr_id") or ""), by=by):
        return None                              # this answer's act already ran (the model's own call took it)
    if entry.get("consent") == "ask_consent":
        # his answer is the candidate the screen chose — `#0` yes, `#1` no — or a reply that IS one of the two
        from nucleo.cli.worker_api_answer import decision
        yes = decision(str(entry.get("question") or ""), text, choice, entry.get("options")) == "yes"
        _decided(uid, entry, "yes" if yes else "no", by)
        payload = dict(retained.get("payload") or {}) if yes else None
        if payload is None:
            from nucleo import circuit
            circuit.settle(row=uid, state="cancelled", by="him", why="not_confirmed")
            return None
        if (moved := _ca.recount(entry, row=uid)):    # his ONE yes, read above: counted again before it runs (P5)
            if moved["outcome"] == "already":
                from nucleo import circuit
                circuit.settle(row=uid, state="done", why="already_so")
            return {**moved, "row": uid}
    else:
        payload = bound(retained, text, choice)
    if not (wid and action) or payload is None:
        return None
    slot = str(retained.get("slot") or "")
    if slot and (dup := inline_ask._recent(wid, action, payload, slot)) and dup != uid:
        # The same turn's own act already REACHED exactly this candidate on another row: one answer, one act.
        from nucleo import circuit
        circuit.settle(row=uid, state="done", why="already_left", outcome=str(dup))
        return {"ok": True, "already": True, "row": dup}
    ledger.resumed(uid)
    inline_ask._remember(wid, action, slot, str(payload.get(slot) or "") if slot else "", uid)
    row = ledger.get(uid) or {}
    from nucleo.acts import data_ops
    return await data_ops.dispatch_and_report(wid, action, payload, row=uid,
                                              text=str(row.get("goal") or row.get("title") or ""))


def _decided(uid: str, entry: dict, said: str, by: str = "") -> None:
    """His ONE read answer, on its entry before anything runs (`decision`: yes | no): what the turn says reads it,
    never his words again (V2-950 P4). No field — the door took no decision, and the question is handed back."""
    from nucleo.circuit import asker
    entry["decision"] = said
    asker.keep(uid, entry, by=by or getattr(entry, "by", ""))
