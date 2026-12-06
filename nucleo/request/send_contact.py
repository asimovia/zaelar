"""nucleo/request/send_contact.py — the send worker's bridge act `find_contact`: WHO his word can be.

The worker hands over the name he said; it gets back the rows of his contacts RANKED, each with how sure the match
is (`widgets/contactos/who`), and — before any of them — the conversation he has open when his word names it. A word
of his that nobody carries makes the answer `partial`: names to ask him among, never a match (measured 2026-11-18:
a first name plus a word no row had came back as six people of that first name, as if they were the answer).
"""
from __future__ import annotations

from loguru import logger

#: How each person a task reaches was resolved, on the task row only (INI-084 E1): `{contact id: {how, word, name, of}}`
#: — `door` (a row of his contacts carries his word), `deduced` (only his memory points at her, for that `word`, one of
#: `of` people) or `said` (his yes to the question that named her, or his pick among them); `shown` once a question
#: showed him whom his word was taken to be. Written by code, never by the model.
SLOT = "resolved"
DEDUCED, DOOR, SAID = "deduced", "door", "said"


def _note(e: Exception) -> None:
    logger.debug(f"send_contact: {type(e).__name__}: {e}")


def find_contact(name: str) -> dict:
    """Bridge act `find_contact`: who his word can be — the rows of his contacts, RANKED, each with how sure the
    match is (`widgets/contactos/who.find`: word, sound, stem, a slip of spelling, any order, an address that sounds
    like it), and their channels. `match` says what the worker holds: `one` person, `several` to ask among, or
    `partial` — some word he said is on these rows and `unmatched` is on nobody's: a question with names, never a
    match — or `deduced`: no row carries his word and his memory points at these (INI-084: a deduction never
    authorizes; once he names her himself, `set_alias`, his word is on her row)."""
    q = " ".join(str(name or "").split())
    if not q:
        return {"ok": False, "error": "find_contact needs the name or description he used"}
    rows, match, unmatched = [], "", []
    try:
        from widgets.contactos import data as _cd, digest as _dg, who
        got = who.find(q)
        match, unmatched = got["confidence"], list(got["unmatched"])
        for r in got["people"]:
            row = dict(_dg._aka(r["contact"]), confidence=r["confidence"], by=r.get("by") or "")
            row.pop("phone", None)                     # who and by which platforms; a number is nothing he asked for
            if r["missing"]:
                row["not_in_the_name"] = list(r["missing"])
            rows.append(row)
        if got.get("more") and rows:
            rows[-1]["more"] = got["more"]
        if not rows:
            match, rows = "", list(_cd.people_named(q, limit=6) or [])
    except Exception as e:  # noqa: BLE001
        _note(e)
    if not rows:
        try:
            from nucleo.memory_agent import contacts as _mc
            rows = [{"name": w.get("name"), "contact_id": w.get("contact_id"),
                     "why": [x.get("text") for x in (w.get("evidence") or [])][:2]} for w in _mc.who(q)]
            match = "deduced" if rows else ""
        except Exception as e:  # noqa: BLE001
            _note(e)
    out = {"query": q, "people": rows,
           "note": "one person → use that name; several → ask him which, naming them; none → ask him who it is"}
    if match:
        out["match"] = match
    if match == "deduced":     # one question end to end (INI-084 R3): the exit door's, which shows whom it took
        out["note"] = ("NOBODY in his contacts carries his words: `people` are who his memory DEDUCES (`why`). " + (
            "One person: go on with her and do not ask him yourself — the exit door asks him, showing whom his word "
            "was taken to be" if len(rows) == 1 else "Ask him which, with `options` = their `name`s exactly as "
            "given; never pick one"))
    if match == "partial":
        out["unmatched"] = unmatched
        out["note"] = ("NOBODY in his contacts carries every word he said" + (f" (no one has «{' '.join(unmatched)}»)"
                       if unmatched else "") + ": `people` only share part of the name, closest first. That is not a "
                       "match — ask him which he means, naming them; never pick one")
    front = _in_front(q) or (_front_shares(q) if match in ("partial", "") else {})
    if front.get("shares"):   # he is looking at somebody a word of his names and the rest does not: asked FIRST
        out["in_front"] = front
        out["note"] = ("`in_front` is the conversation he has open; it carries part of the name he said. Ask him if he "
                       "means that one, naming it first. " + out["note"])
    elif front:    # what he is LOOKING AT is the first reading of the name (measured 2026-11-18: her chat was open
        out["in_front"] = front        # and the message was offered to another row of hers, by mail)
        out["note"] = ("`in_front` is the conversation he has open and his word names it: write THERE — pass its "
                       "`name` as the contact" + ("; somebody else holds that word as his own for them: ask him which "
                                                  "of the two, the open one first" if front.get("ask") else "")
                       + ". Otherwise: " + out["note"])
    return {"ok": True, "result": out}


def _front_shares(name: str) -> dict:
    """The conversation open on the messaging card when it carries PART of the name he said and no row carries all
    of it: `{name, platform, shares: True}`; {} otherwise."""
    try:
        from widgets import directory
        from widgets.contactos import who
        from widgets.mensajeria import data as _md
        from widgets.messages.outbound import in_front
        front = in_front.conversation(_md.load_db())
        if not front or not front.get("name"):
            return {}
        owner = directory.find_by_channel(front["platform"], front["chatId"]) or {}
        seen = {"name": front["name"], "knownAs": [{"name": n} for n in (directory.names(owner) if owner else [])],
                "aliases": list(owner.get("aliases") or [])}
        if who.score(directory._norm(name), seen)["confidence"] == "partial":
            return {"name": front["name"], "platform": front["platform"], "shares": True}
    except Exception as e:  # noqa: BLE001 — unread: the directory's rows alone
        _note(e)
    return {}


def _in_front(name: str) -> dict:
    """The conversation open on the messaging card when `name` names it (`mensajeria/outbound/in_front`); {} else."""
    try:
        from widgets import directory
        from widgets.mensajeria import data as _md
        from widgets.messages.outbound import in_front
        got = in_front.named(_md.load_db(), name, "", directory) or {}
        if got.get("ok"):
            return {"name": got["name"], "platform": got["platform"]}
        if got.get("ask"):
            return {"name": str(got["ask"][0].get("name") or ""), "ask": [str(c.get("name") or "") for c in got["ask"][1:]]}
    except Exception as e:  # noqa: BLE001 — unread: the directory's rows alone, as before
        _note(e)
    return {}


def keep(rec, got: dict) -> None:
    """Note on the task how each person of this `find_contact` answer was resolved — its `match` (`one` is `door`;
    `several`, `partial` and `deduced` as they are) — with the word it was asked for. A `deduced` is lifted only by his
    yes (`said`, never lowered) or by the SAME word found on her row as HIS alias (`by: alias`): a lookup by the name
    the guess handed out, or by a name the worker wrote on her row, does not lift it."""
    res = (got or {}).get("result") or {}
    match, word = str(res.get("match") or ""), _word(res.get("query"))
    how = match if match in (DEDUCED, "several", "partial") else DOOR
    held = resolved(rec)
    for r in (r for r in res.get("people") or [] if isinstance(r, dict)):
        cid, was = str(r.get("contact_id") or r.get("id") or ""), held.get(str(r.get("contact_id") or r.get("id") or ""))
        if cid and (was or {}).get("how") != SAID and ((was or {}).get("how") != DEDUCED or _lifts(was, how, r, word)):
            held[cid] = {"how": how, "word": word, "name": str(r.get("name") or ""), "of": len(res.get("people") or [])}
    _put(rec, held)


def _lifts(was: dict, how: str, row: dict, word: str) -> bool:
    """Does this answer lift a deduction? Only his word on her row: the same word, matched by HIS alias."""
    return how == DOOR and row.get("by") == "alias" and was.get("word") == word


def said(rec, call: dict) -> None:
    """His yes to the question that named them (the retained `widget_data` call he answered): every recipient of it
    the task only deduced is now `said` by him, so a second act of the same task to her does not ask again (lasting,
    on her row: E2)."""
    from nucleo import on_his_behalf as _ob
    wid, act, inner = _ob._resolve(call or {})
    held = resolved(rec)
    if not wid or not act or not any(v.get("how") == DEDUCED for v in held.values()):
        return
    channel = str(inner.get("platform") or inner.get("channel") or "")
    hit = [cid for cid in _ids_of(wid, act, inner, channel) if (held.get(cid) or {}).get("how") == DEDUCED]
    if hit:
        _put(rec, {**held, **{cid: {**held[cid], "how": SAID} for cid in hit}})
    for cid in hit:
        _learns(rec, cid, held[cid])


def _learns(rec, cid: str, was: dict) -> None:
    """Lasting (E2), only when all of it holds: the question he said yes to SHOWED whom his word was taken to be
    (`shown`), the word was one person's alone (`of` 1), and the word is HIS on this task (`his_own_words`) — not one
    the worker chose. Then it is his word on her card, by the card's own door (`directory.learn`)."""
    from nucleo.workers.exit_risk import his_own_words
    from widgets import directory
    word = str(was.get("word") or "")
    if was.get("shown") and int(was.get("of") or 0) == 1 and his_own_words(str(getattr(rec, "uid", "") or ""), word):
        directory.learn(cid, word)


def shown(rec, wid: str, act: str, inner: dict, channel: str, q: str | None) -> str | None:
    """The door's question for an act that reaches somebody the task only deduced, led by whom his word was taken to be
    (one declared sentence per person, his word and her name quoted so a rewording keeps them) — and that it was shown,
    marked on the task: what his yes to THIS question may make lasting."""
    held = resolved(rec)
    hit = [c for c in deduced_among(rec, wid, act, inner, channel) if held[c].get("word") and held[c].get("name")]
    if q is None or not hit:
        return q
    from i18n import langs as _lg
    line = _lg.current_language().worker_binding_shown
    _put(rec, {**held, **{c: {**held[c], "shown": True} for c in hit}})
    return " ".join(line.format(word=held[c]["word"], name=held[c]["name"]) for c in hit) + " " + q


def chose(uid: str, picked: str) -> None:
    """His pick among the people a deduction offered (an option of the worker's question, as given): that one is
    `said` on the task, so the exit door does not ask again. Never lasting: the word named several (A3)."""
    rec = type("Row", (), {"uid": str(uid or "")})()
    held = resolved(rec)
    hit = [c for c, v in held.items() if v.get("how") == DEDUCED and str(v.get("name") or "") == str(picked or "")]
    if len(hit) == 1:
        _put(rec, {**held, hit[0]: {**held[hit[0]], "how": SAID}})


def resolved(rec) -> dict[str, dict]:
    """`{contact id: {how, word}}` this task resolved — read from its row, the one copy."""
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return {}
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, SLOT)
    except Exception as e:  # noqa: BLE001 — unread: nothing was resolved for it here
        _note(e)
        return {}
    return {str(k): dict(v) for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def deduced_among(rec, wid: str, act: str, inner: dict, channel: str = "") -> list[str]:
    """The contacts this act reaches that the task knows ONLY by deduction: a deduction informs and never authorizes
    (INI-084 §8.1 rule 3) — the exit door asks him, naming them."""
    held = resolved(rec)
    if not any(v.get("how") == DEDUCED for v in held.values()):
        return []
    return [cid for cid in _ids_of(wid, act, inner, channel) if (held.get(cid) or {}).get("how") == DEDUCED]


def _ids_of(wid: str, act: str, inner: dict, channel: str) -> list[str]:
    """The contact each recipient this act declares (`who_of`) means: her id as written, the one person her name,
    number or address means (`subject_id`), or the conversation her row holds (`find_by_channel`: a chat id)."""
    from nucleo import on_his_behalf as _ob
    from widgets import directory
    out: list[str] = []
    for w in _ob.who_of(wid, act, inner):
        ids = [w, directory.subject_id(w, channel), str((directory.find_by_channel(channel, w) or {}).get("id") or "")]
        out += [i for i in dict.fromkeys(ids) if i and i not in out]   # a name or number kept as is matches no id
    return out


def _word(q) -> str:
    return " ".join(str(q or "").lower().split())


def _put(rec, held: dict) -> None:
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return
    try:
        from nucleo.circuit import ledger
        ledger.store().artifact_put(uid, SLOT, held)
    except Exception as e:  # noqa: BLE001 — unwritten: the exit door asks as it would with no note
        _note(e)
