"""nucleo/request/inline_ask.py — an inline act a door answered with a consent ASK makes ITS row wait (V2-851 §3/§3a).

Before: «send a message to Raquel» with two Raquels ran inline in the turn, the door refused with its question, the
turn's mouth said it — and the row ended `failed`. Nothing durable was asked, no `ask_id` could be answered by screen,
and his next words only worked if the model happened to call the door again.

Now a refusal that IS a consent ASK — the door names the candidates (`candidates` + the payload `slot` they fill:
ASK_WHICH) or the facts it lacks (`needs`: ASK_FACT), or says `consent: ask_consent` — goes through THE asker
(`nucleo/circuit/asker`) exactly as a worker's question does: the row waits for his answer with its `ask_id`, the act
is retained on the row's `ask` artefact ({widget, action, payload, slot, candidates}), and the `ask` event puts the
question on screen. The row is never settled `failed` for it.

The answer (the screen's route, or the model's `task_say` on a later turn) resumes THAT row: when it is a plain pick
among the door's declared candidates (or a yes to its consent) the retained act re-runs through the same door with the
answer bound into its slot (`rerun`) — never a new row, never a model run. An answer about an act that LEAVES which
needs composing goes to a Brain Worker on the same row instead (`nucleo/request/answered_task`, V2-851 F2e). Which
candidate he named is the choice the screen sends over the declared candidates; his words are
never matched here. The door's echo then settles the row through `circuit.settle`, as any inline act's.
"""
from __future__ import annotations

import threading
import time

from nucleo.request import acts_of, base, note
from voice import trace as _trace

#: How long a re-run's slot value is remembered, so the same act the model ALSO calls on the answer turn is not sent
#: twice (the answer already sent it). Not a matcher: the key is the declared slot value, exact.
RECENT_S = 120.0
_RECENT: dict = {}
_LOCK = threading.Lock()
#: Rows an answer is resuming (`answered_task.start`): {row: (widget, actions, candidates, at, turn)}. The answering
#: TURN's model calling the same act is that same answer — never a second send; a later turn's call is a new order.
_RESUMING: dict = {}
#: What `ask_outside_door.held` retains for our own question: his request, the card and its acts.
UTTERANCE = "utterance"
#: How long our own question about an act of a card takes the model's call of that act as his answer (`claim`): the
#: conversation, not for ever — a call days later is a new order.
OFFER_S = 600.0


def verdict_of(res) -> dict | None:
    """The consent ASK a door's refusal carries, or None when it is a plain refusal. The door measured the candidates
    and the missing facts; the ONE rule (`consent.decide`) says which question that is."""
    from nucleo import consent
    if not isinstance(res, dict) or res.get("ok") is not False:
        return None
    cands = [str(c) for c in (res.get("candidates") or []) if str(c or "").strip()]
    needs = [str(n) for n in (res.get("needs") or []) if str(n or "").strip()]
    v = str(res.get("consent") or "")
    if not v:
        if not (cands or needs):
            return None
        v = consent.decide(level="routine", missing=needs, candidates=cands, licensed=True)["verdict"]
    if v not in (consent.ASK_FACT, consent.ASK_WHICH, consent.ASK_CONSENT):
        return None
    slot = str(res.get("slot") or (needs[0] if needs else ""))
    if v != consent.ASK_CONSENT and not slot:
        return None                          # an answer with nowhere to go cannot resume the act
    return {"verdict": v, "slot": slot, "candidates": cands if v == consent.ASK_WHICH else []}


def held(row: str, wid: str, action: str, payload: dict | None, res, *, question: str = "", options=None,
         task_id: str = "", retained: dict | None = None, entry: bool = False, source: tuple | None = None) -> str:
    """The door asked: row `row` waits on its question (`retained`: what a consent's yes runs). Its `ask_id`, or "".
    A consent question is built by its ONE entry (`consent_ask.ask_consent`, which calls back with `entry`)."""
    from nucleo import consent
    from nucleo.request import refusal_line
    v = verdict_of(res)
    if not row or v is None:
        return ""
    q = (question or refusal_line.speakable(base(wid), res) or str(res.get("message") or "")).strip()
    if v["verdict"] == consent.ASK_CONSENT and not entry:
        from nucleo.request import consent_ask
        return consent_ask.ask_consent(wid, action, payload, q, row=row, task_id=task_id, retained=retained)[1]
    try:
        from nucleo.circuit import asker, ledger
        from nucleo.runtime_ids import boot_id, next_seq
        from observability import identity
        ask_id = f"{row}-q{boot_id()}-{next_seq('inline.ask')}"    # one id per ASK, unique across restarts
        session = identity.session_id()          # the conversation that asked: its answer resumes this row
        ask = {"ask_id": ask_id, "corr_id": ask_id, "uid": row, "task_id": task_id, "inline": True, "action": action,
               "question": q, "answer": "", "result": None, "session": session,
               "consent": v["verdict"], "candidates": list(options or v["candidates"]),
               "options": list(options or v["candidates"]),
               "said": True,                   # the turn's own mouth said it: the pulse never relays it again
               "retained": {"widget": wid, "action": action, "payload": dict(payload or {}), "slot": v["slot"],
                            "candidates": v["candidates"], **(retained or {})}}
        ledger.store().task_patch(row, session_id=session)
        return asker.ask(row, ask, bus_id=task_id, **({"source": source} if source else {}))
    except Exception as e:  # noqa: BLE001 — a question that could not be made durable leaves the refusal as it was
        note(e)
        return ""


def take(uid: str, ask_id: str, *, by: str = "") -> bool:
    """A fresh caller must win the claim. A nested call must present its explicit reservation."""
    from nucleo.circuit import answer_claim as claim
    if not by:
        return claim.claim(uid, ask_id, channel="call")[0] is True
    c = claim.held(uid, ask_id)
    return claim.holder(c) == by and c.get("state") == claim.STARTED


def reached(wid: str, action: str, res, uid: str) -> None:
    """Record whom the door's act reached, so a waiting row's re-run bound to that same declared candidate within
    `RECENT_S` is the same act, never a second one (exact identity of the door's resolution, never a match of words)."""
    # Who an act that left actually reached, as the door resolved it (`result.to` / `to`): none when it did not leave.
    if not isinstance(res, dict) or res.get("ok") is not True or res.get("already"):
        return
    inner = res.get("result") if isinstance(res.get("result"), dict) else {}
    who = " ".join(str(inner.get("to") or res.get("to") or "").split())
    if who:
        _remember(wid, action, "\x00reached", who, uid)


def _remember(wid: str, action: str, slot: str, value: str, uid: str) -> None:
    now = time.time()
    for k in [k for k, (_u, t) in _RECENT.items() if now - t > RECENT_S]:
        _RECENT.pop(k, None)
    _RECENT[(base(wid), action, slot, " ".join(str(value or "").split()).casefold())] = (uid, now)


def _recent(wid: str, action: str, payload: dict | None, slot: str = "") -> str:
    """The row whose act already carried this exact slot value — or, for `slot`, already REACHED that value."""
    now = time.time()
    for (w, a, key, value), (uid, t) in list(_RECENT.items()):
        if (w, a) != (base(wid), action) or now - t > RECENT_S or not value:
            continue
        want = " ".join(str((payload or {}).get(slot if key == "\x00reached" else key) or "").split()).casefold()
        if key == "\x00reached" and not slot:
            continue
        if value == want:
            return uid
    return ""


def _named(payload: dict | None, retained: dict) -> str:
    """The declared candidate this call names in the retained slot — or, with no slot (a question Flash asked
    itself), in any of the call's values. Exact identity with a candidate, never a reading of words."""
    cands = {" ".join(str(c).split()).casefold() for c in retained.get("candidates") or []}
    slot = str(retained.get("slot") or "")
    values = [(payload or {}).get(slot)] if slot else list((payload or {}).values())
    for v in values:
        got = " ".join(str(v or "").split()).casefold() if isinstance(v, str) else ""
        if got and got in cands:
            return got
    return ""


def resuming(uid: str, retained: dict) -> None:
    """An answer resumes row `uid` in this turn (its trace): the same act this turn calls meanwhile is that answer's."""
    now = time.time()
    for k in [k for k, v in _RESUMING.items() if now - v[3] > RECENT_S]:
        _RESUMING.pop(k, None)
    _RESUMING[uid] = (base(retained.get("widget")), acts_of(retained), list(retained.get("candidates") or []), now,
                      _trace.current())


def claim(wid: str, action: str, payload: dict | None, *, reservation: dict | None = None) -> tuple[str, bool | None]:
    """The same act called again naming one of a waiting row's DECLARED candidates is his answer reaching the door:
    `(row, False)` — it runs on THAT row, never a new one. `(row, True)` when an answer already sent exactly this
    within `RECENT_S` (the model re-calling the act the answer re-ran). `("", False)` otherwise."""
    try:
        # The payload as the door will read it: the manifest's own keys (`widgets.contract.fold_aliases`). The model
        # may name the slot under a synonym (`name` for `contact`); reading the raw key missed his answer.
        from widgets import contract
        payload = contract.fold_aliases(base(wid), action, dict(payload or {}))
    except Exception as e:  # noqa: BLE001
        note(e)
        payload = dict(payload or {})
    candidate = ""
    try:
        # The row an answer is already resuming with this act (same card, a declared act, a declared candidate when
        # the question named some) IN THIS TURN: the answering turn's own call. The turn is a fact (its trace), not
        # the clock — a later turn calling the same act is his new order, and it runs.
        now = time.time()
        for uid, (w, acts, cands, at, turn) in list(_RESUMING.items()):
            if now - at <= RECENT_S and turn == _trace.current() and w == base(wid) and action in acts and (
                    not cands or _named(payload, {"candidates": cands})):
                return uid, True
        from nucleo.circuit import asker
        from nucleo.cli import worker_api
        for a in worker_api.open_asks():
            art = asker.artefact(a["task_id"])
            ret = art.get("retained") or {}
            if not art.get("inline") or base(ret.get("widget")) != base(wid) or action not in acts_of(ret):
                continue
            got = _named(payload, ret)
            if not got and ret.get("kind") == UTTERANCE and not ret.get("candidates") and _offer_open(a, art):
                got = "call"              # A5: the answering turn's own call of the act our question was about
            if got:
                from nucleo.circuit import answer_claim as claims
                uid, aid = a["task_id"], a["ask_id"]
                candidate = uid
                ok, source = claims.claim_observed(uid, aid, art)
                if not ok:
                    return uid, True if source.get("state") == claims.DONE else None
                by = claims.holder(source["claim"])
                if claims.start(uid, aid, ret, by=by):
                    claims.release(uid, aid, by=by)
                    return uid, None
                art = asker.artefact(uid)
                if (art.get("ask_id") != aid or art.get("gen") != source["gen"] or art.get("rev") != source["rev"] + 1
                        or claims.holder(art.get("claim") or {}) != by or art["claim"]["state"] != claims.STARTED):
                    claims.release(uid, aid, by=by, ran_nothing=True)
                    return uid, None
                art.update(state="approved", answer=got, answered_at=time.time())
                if not asker.keep(uid, art, by=by):
                    claims.release(uid, aid, by=by, ran_nothing=True)
                    return uid, None
                if reservation is not None:
                    reservation.update(uid=uid, ask_id=aid, by=by, entry=art)
                _remember(wid, action, str(ret.get("slot") or ""), got, a["task_id"])
                return a["task_id"], False
        dup = _recent(wid, action, payload)
        if dup:
            return dup, True
    except Exception as e:  # noqa: BLE001
        note(e)
        return candidate, None
    return "", False


def complete(reservation: dict, result, *, unknown: bool = False) -> None:
    """Only the dispatching call settles a direct answer, after the effect has returned."""
    if reservation:
        from nucleo.circuit import answer_claim as claims, asker, ledger
        uid, by, art = reservation["uid"], reservation["by"], reservation["entry"]
        art.update(state="answered", result=result)
        finish = claims.UNKNOWN if unknown else claims.DONE
        if not asker.keep(uid, art, by=by, finish=finish):
            claims.settle(uid, reservation["ask_id"], by, None if unknown else True)
        elif not unknown:
            ledger.resumed(uid, receipt=art)


def _offer_open(ask: dict, art: dict) -> bool:
    """Was our question about an act of the card asked within the conversation (`OFFER_S`)? Read off the row's own
    clock (`since`, else the artefact's `created`), never off his words."""
    at = float(ask.get("since") or art.get("created") or 0)
    return bool(at) and time.time() - at <= OFFER_S


from nucleo.request.inline_answer import bound, rerun  # noqa: E402,F401 — moved (A5), imported back under their names
