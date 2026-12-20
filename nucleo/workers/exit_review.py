"""One worker decision on one operator intervention and one exact call. A citation proves authorship only."""
from __future__ import annotations

import time
import unicodedata
from typing import Literal

from nucleo.circuit import ask_trace, later, ledger
from nucleo.workers import exit_risk, task_record

SLOT = "exit_reviews"
Consent = Literal["waive", "ask", "revoke"]


def _digest(**fields):
    return ask_trace.terms_of({"retained": fields})


def initial(row):
    """The order is sequence zero. Reopening cuts it off, just as it cuts off earlier citations."""
    card = (row.get("progress") or {}).get(ledger.CARD) or {}
    text = card.get("heard")
    if not text or not card.get("operator_iv") or card.get("renewed_at"):
        return {}
    return {"id": _digest(task=row["id"], order=text, iv=card["operator_iv"], born=row.get("created_at")), "seq": 0, "plan": 0}


def exact(payload, *, effective=False, pin=False):
    """Preserve every argument and the widget's resolved values, including the complete ordered batch."""
    from nucleo import on_his_behalf
    from widgets import contract
    wid, name, inner = on_his_behalf._resolve(payload)
    call = contract.fold_aliases(wid, name, {k: v for k, v in inner.items()
                                           if k not in (exit_risk.CONFIRMED_BY, "_lane", "playbook")})
    if effective:
        from widgets import hooks
        try:
            bound = hooks.call(wid, "bound", name, call, review=True, strict=True, wait=hooks.PASSING_S)
            if bound is not hooks.NONE:
                if not isinstance(bound, dict) or bound.get("ok") is False:
                    raise ValueError("unresolved call")
                call = bound
                if pin:
                    inner.update(call)
        except Exception as exc:
            raise ValueError("unverified delivery") from exc
    return _digest(widget=wid, action=name, call=call, resolved=exit_risk._card_values(wid, name, call),
                   channel=exit_risk.klass(wid, name, call), at=payload.get(later.RUN_AT, ""),
                   late=later.if_late(payload.get(later.IF_LATE)))


def prepare(update, scope):
    from nucleo.request import consent_ask
    act = update.get("act") or {}
    if act.get("action") != "widget_data" or scope == ["task"]:
        return {}
    call, bad = later.lift("widget_data", act["payload"])
    if bad:
        return {}
    _, _, inner = consent_ask.act_of(act)
    quote = str(inner.get(exit_risk.CONFIRMED_BY) or "").strip()
    return {"ref": exact(call), "effective": exact(call, effective=True) if update["decision"] in ("ask", "waive") else "",
            "quote": quote, "decision": update["decision"], "scope": scope}


def _instructions(text, citation=""):
    """Never join spans. An ambiguous apostrophe can only be part of a verbatim contraction."""
    text = text or ""
    marks, internal = [], []
    for i, char in enumerate(text):
        if char in ("'", "’") and i and text[i-1].isalnum() and text[i+1:i+2].isalnum():
            internal.append(i)
        elif char in "'`´″״「」『』《》〈〉﹁﹂﹃﹄＇｢｣" or unicodedata.category(char) in ("Pi", "Pf") or "QUOTATION MARK" in unicodedata.name(char, ""):
            marks.append(i)
    spans = [(0, marks[0] if marks else len(text))]
    if len(marks) == 2:
        left, right = marks
        pairs = "'' \"\" “” ‘’ «» »« ‹› ›‹ 「」 『』 „“ ‚‘ 《》 〈〉 ＂＂ ”” ’’ ❝❞ ❛❜ ``".split()
        if text[right-1] != '\\' and text[left] + text[right] in pairs:
            spans.append((right+1, len(text)))
    for start, end in spans:
        pos = text.replace("’", "'").find(citation.replace("’", "'"), start, end)
        limit = next((i for i in internal if start <= i < end and not (start <= pos < i < pos+len(citation)-1)), end)
        yield text[start:end] if len(internal) == 1 and not marks and pos > limit+1 else text[start:limit]


def _source(uid, text, at, decision):
    # Old proofs stored only the source digest. They cannot establish which side of a quote was cited.
    bound = decision == "waive" and list(_instructions(text)) != [text]
    return _digest(uid=uid, text=text, at=at, **({"outside_quotes": True} if bound else {}))


def record(row, slots, rows, line, update, prepared):
    """Called under the task lock. Only a new intervention can change the decision over an identical call."""
    if not prepared or not line or line.get("id") != update.get("id") or line.get("seq") != update["seq"]:
        return False
    if row.get("state") not in ledger.store().LIVE_STATES or line.get("source", "operator") != "operator":
        return False
    card = (row.get("progress") or {}).get(ledger.CARD) or {}
    if line.get("at", 0) < (card.get("renewed_at") or 0):
        return False
    text = line.get("text") if line["seq"] else card.get("heard")
    quote = prepared["quote"]
    if prepared["decision"] == "waive" and not any(exit_risk.quoted(part, quote) for part in _instructions(text, quote)):
        return False
    current = next((r for r in reversed(rows) if r.get("decision")), {})
    plan = current.get("plan", 0)
    if update.get("plan") != plan or (not line["seq"] and plan):
        return False
    known = slots.get(SLOT, {})
    key = prepared["ref"]
    proof = dict(id=line["id"], seq=line["seq"], plan=plan, decision=prepared["decision"],
                 scope=prepared["scope"], citation=_digest(quote=quote), ref=key)
    if prepared["effective"]:
        proof["effective"] = prepared["effective"]
    proof["source"] = _source(row["id"], text, line.get("at"), proof["decision"])
    proof["authorization_id"] = _digest(proof=proof)
    old = known.get(key)
    if old and old["seq"] >= proof["seq"]:
        return old == proof
    slots.setdefault(SLOT, {})[key] = proof
    return True


def invalidate(slots, decision: task_record.Decision | Consent, scope):
    if decision not in ("change", "stop", "wait", "defer") or SLOT not in slots:
        return
    for proof in slots[SLOT].values():
        if proof["decision"] != "revoke" and (scope == ["task"] or set(scope).intersection(proof["scope"])):
            proof["decision"] = "invalidated"


def verified(proof, row, rows):
    """The exact source must still exist. A later identical phrase is a different intervention."""
    card = (row.get("progress") or {}).get(ledger.CARD) or {}
    if proof["seq"]:
        line = next((r for r in rows if r.get("id") == proof["id"] and r.get("seq") == proof["seq"]), {})
        if line.get("source") != "operator" or line.get("at", 0) < (card.get("renewed_at") or 0):
            return False
        text, at = line["text"], line["at"]
    else:
        if initial(row).get("id") != proof["id"]:
            return False
        text, at = card.get("heard"), None
    return proof["source"] == _source(row["id"], text, at, proof["decision"])


def _veto(known, keys):
    return next((p for p in known.values() if p["decision"] == "revoke" and set(keys).intersection(p["scope"])), {})


def _clock(payload, art):
    return {**payload, later.RUN_AT: art["display"], later.IF_LATE: art.get(later.IF_LATE)}


def clock_question(uid):
    """Bind the new question to the exact review requesting it. A later review needs its own answer."""
    st = ledger.store()
    clock = st.artifact_get(uid, later.SLOT) or {}
    origin = clock.get("origin_review")
    if origin:
        known = (st.artifact_get(clock["from"], SLOT) or {}).get(origin["ref"], {})
        if known.get("decision") == "ask":
            return known["authorization_id"]
    return ""


def check(claim, row, slots, ref):
    """Inside the locked transition. A timed child owns execution, while its parent owns the order and veto."""
    from nucleo.workers import ended
    art = slots.get(later.SLOT) or {}
    origin = art.get("origin_review") or {}
    if not origin:
        proof, known = claim.review, slots.get(SLOT, {})
        if _veto(known, claim.terms + claim.keys):
            return "revoked"
        if proof and proof.get("decision") == "waive":
            if proof.get("ref") != ref or known.get(ref) != proof or not verified(proof, row, slots.get(task_record.SAID_SLOT, [])):
                return "permission"
        return ""
    uid = art.get("from")
    parent = ledger.get(uid) if uid else None
    if not parent or row.get("parent_id") != uid or parent.get("state") in ("cancelled", "failed") or ended.paused(parent):
        return "origin_inactive"
    if ref != origin["ref"]:
        return "origin_changed"
    st = ledger.store()
    lines = st.artifact_read(uid, task_record.SAID_SLOT) or []
    latest = task_record.latest(lines)
    if task_record.waiting_in(lines, time.time()):
        return "origin_pending"
    for key in ["task", *claim.terms, *origin["keys"]]:
        intent = latest.get("intents", {}).get(key, {})
        if intent.get("plan", 0) > origin["plan"] or intent.get("decision") in ("wait", "stop"):
            return "origin_changed"
    reviews = st.artifact_read(uid, SLOT) or {}
    known = reviews.get(ref) or {}
    renewed = (known.get("decision") == "ask" and known.get("authorization_id")
               and known["authorization_id"] == claim.review.get("answered") and verified(known, parent, lines))
    satisfied = renewed or art.get("approved") == "asked" and known == origin["review"] and known.get("seq", 0) <= origin["seq"]
    if _veto(reviews, claim.terms + origin["keys"]) or (known.get("decision") in ("ask", "invalidated") and not satisfied):
        return "origin_permission"
    if not renewed and origin["review"] and (origin["review"] != known or not verified(known, parent, lines)):
        return "origin_permission"
    for prior in ask_trace.decisions(uid, "", row=parent):
        if prior.get("outcome") in ("declined", "unknown", "pending", "held") and set(claim.terms).intersection(
                [prior["terms"]] if isinstance(prior.get("terms"), str) else prior.get("terms", [])):
            return "origin_held"
    return ""


def find(uid, payload, cited):
    """Read the decision for this call. The same proof is checked under lock at reservation and at start."""
    try:
        st = ledger.store()
        clock = st.artifact_read(uid, later.SLOT) or {}
        origin = clock.get("origin_review") or {}
        from nucleo.workers import exit_claim
        if origin:
            uid, payload = clock["from"], _clock(payload, clock)
        known = st.artifact_read(uid, SLOT) or {}
        if not known:
            return {}
        terms, keys = exit_claim._keys("widget_data", payload, "")
        if veto := _veto(known, terms + keys):
            return veto
        proof = known.get(exact(payload)) or {}
        if proof.get("decision") == "waive":
            if proof.get("effective") != exact(payload, effective=True):
                return {}
            if not verified(proof, ledger.get(uid) or {}, st.artifact_read(uid, task_record.SAID_SLOT) or []):
                return {}
            if origin:
                return proof if proof == origin.get("review") else {}
            if proof["citation"] != _digest(quote=cited) or not exit_risk.his_own_words(uid, cited):
                return {}
        return proof
    except Exception:  # noqa: BLE001 — no verifiable waiver
        task_record.trace(uid, {}, "gate", reason="unverified")
        raise


def event(rec, action, ex, channel, started):
    """No recipient, free-form channel, widget slots or spoken content belongs to this event."""
    from connectors.messaging import control
    from nucleo.workers import exit_claim
    uid = str(getattr(rec, "uid", "") or "")
    try:
        _, keys = exit_claim._keys(action, ex.payload, "")
        proof = ex.review or task_record.latest(ledger.store().artifact_get(uid, task_record.SAID_SLOT) or [])
        task_record.trace(uid, proof, "gate", channel if channel in (*control.PLATFORMS, "mesh") else "other",
                          act_ref=keys[0], decision=ex.verdict, reason=ex.review.get("decision", "policy"),
                          authorization_id=proof.get("authorization_id", ""), gate_ms=round((time.monotonic() - started) * 1000))
    except Exception:  # noqa: BLE001 — never interrupt an exit
        task_record.trace(uid, {}, "gate", "other", decision=ex.verdict, reason="unavailable")
