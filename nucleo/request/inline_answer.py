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


async def _delete(ret: dict) -> dict:
    from widgets import lifecycle
    return await lifecycle.delete_widget(str(ret.get("widget") or ""), "flash")


async def _restore(ret: dict) -> dict:
    from widgets import lifecycle
    return await lifecycle.restore_widget(str(ret.get("widget") or ""), "flash")


async def _cluster(ret: dict) -> dict:
    from connectors import meshkore
    from connectors.meshkore import send_gate
    tag = send_gate.confirmed_tag(ret.get("op") or {})
    if tag is None:
        return {"ok": False, "error": "not a cluster act"}
    written = await meshkore.dispatch_tag(*tag)
    if tag[0] == "cluster.send":
        return {"ok": written is not None, "outcome": "submitted" if written is not None else "uncertain"}
    return {"ok": True}


#: The acts that are not a card's data-op but still wait for his yes on a ROW (V2-857 phase 3, «sí, tarea con fila»):
#: deleting or restoring a card, connecting a cluster, a held cluster send — what his yes runs (`inline_ask.rerun`).
ACTS = {f.__name__.lstrip("_"): f for f in (_delete, _restore, _cluster)}   # keyed by its door's own name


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
    from nucleo.request import consent_ask as _ca
    if not by and (retained.get("kind") in _ca.ACTS or retained.get("kind") == "start" or entry.get("consent") == "ask_consent"):
        return await _direct(uid, entry, text, choice)
    if retained.get("kind") == "start":          # a parked errand's question (V2-857 P0-1): its yes relaunches it
        from nucleo.dispatch import confirm as _dc
        return _dc.rerun_start(uid, entry, text, choice, by=by)
    if retained.get("kind") in _ca.ACTS:         # a card's delete/restore, a cluster connect or send (phase 3)
        said = entry.get("decision")
        if said is None:                         # not a decision: the question stays open, the row waits
            return {"ok": False, "row": uid, "unclear": True}
        if not inline_ask.take(uid, str(entry.get("ask_id") or ""), by=by):
            return {"ok": False, "row": uid, "unclear": True}
        yes = said == "yes"
        if not _decided(uid, entry, said, by):
            return {"ok": False, "row": uid, "unclear": True}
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
        return {"ok": False, "row": uid, "unclear": True} if by else None
    if entry.get("consent") == "ask_consent":
        # his answer is the candidate the screen chose — `#0` yes, `#1` no — or a reply that IS one of the two
        said = entry.get("decision")
        if not said or not _decided(uid, entry, said, by):
            return {"ok": False, "row": uid, "unclear": True}
        yes = said == "yes"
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


async def _direct(uid, entry, text, choice):
    """A direct caller uses the same answer door and reads only its own generation's result."""
    from nucleo.circuit import answer_claim, asker, ledger
    from nucleo.cli import worker_api_answer as door
    aid = entry["ask_id"]
    won, source = answer_claim.claim_observed(uid, aid, entry)
    if not won:
        return None
    gen, by = source["gen"], answer_claim.holder(source["claim"])
    if not await door.claimed(uid, aid, text, by, choice=choice):
        return None
    art = asker.artefact(uid)
    if art.get("gen") != gen:
        art = (ledger.store().artifact_get(uid, answer_claim.GENS_SLOT) or {}).get(gen, {})
    c = art.get("claim") or {}
    if (art.get("ask_id") == aid and art.get("gen") == gen and art.get("rev", 0) > source["rev"]
            and answer_claim.holder(c) == by and c.get("state") == answer_claim.DONE):
        return art.get("result")


def _decided(uid: str, entry: dict, said: str, by: str = "") -> bool:
    """His ONE read answer, on its entry before anything runs (`decision`: yes | no): what the turn says reads it,
    never his words again (V2-950 P4). No field — the door took no decision, and the question is handed back."""
    from nucleo.circuit import asker
    entry["decision"] = said
    if not asker.keep(uid, entry, by=by or getattr(entry, "by", "")):
        return False
    current = asker.artefact(uid)
    return all(current.get(k) == entry.get(k) for k in ("ask_id", "gen", "rev", "decision"))
