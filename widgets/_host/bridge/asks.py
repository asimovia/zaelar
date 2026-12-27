"""His yes for what leaves: the one question about it, in the words of the host, and what that yes sends, which is what he was shown.

The core asks and holds the call. When it asks, each part is written down and the call held names it by its id and its digest (`bound`);
his yes runs that call, and nothing else leaves by it. The end is read from the row of the order in `outbox`.
"""
from __future__ import annotations

import json

from connectors import exit as door
from widgets._host import catalog, outbox as O
from widgets._host.bridge import doubts, sends
from widgets._host.folder import part

SHOWN = "_shown"                        # in the call his yes runs: `[id, digest]` of each part. No model is ever given a digest
ORDERS = "outbox"                       # the collection the core reads the end of an order from, by its `ref`
TEXT = 1000                             # characters of each in it
KEPT = 10                               # orders in the copy the core reads
AGAIN = "send_again"
SAYS = "sends again, once, something nobody knows whether it left: it may arrive twice; one at a time"
#: the kind of what may arrive twice: no rule of his was made for that, so none lets it go unasked. Nor does having told him: with a rule
#: that lets mails go, his «ok» to that notice was read as an order, and sent it twice
TWICE = "messaging.send_again@"


def leaves(live, action: str) -> bool:
    act = live.man["acts"].get(action) or {}
    return live.sending and (action == AGAIN or act.get("effect") == "send" and doubts.road(act) in sends.ROADS)


def spec(inner: str, kind: str, takes=()) -> dict:
    """What the present core reads of an act that leaves: a worker's task, with one question, that ends when its order was taken. What it
    `takes` that an order is known by is in that end: without it, his «no» was not known to be about this task, and he was asked again."""
    return {"direct": False, "effects": ["external.send"], "consent_class": kind.partition("@")[0], "confirm_q": "{ask}",
            "done_when": {"widget": inner, "collection": ORDERS, "expect": "added",
                          "where": {"state": "sent", **{w: v for w, v in (("to~", "{to?}"), ("subject", "{subject?}")) if v[1:-2] in takes}}}}


def again(inner: str, kind: str, offered: bool) -> dict:
    return {**spec(inner, kind), "hint": SAYS, "desc": SAYS.capitalize() + ".",
            "payload": {doubts.KEY: "optional: the name or the id of the one he named; if he named none, leave it out and the host asks"},
            **({} if offered else {"row_verb": True})}


def collection(inner: str) -> dict:
    return {"id": "ref", "label": "subject", "ops": ["list"], "prefix": inner[:3],
            "fields": {"subject": "its subject, or the letter it answers or forwards, once it left", "to": "who it is for, once it left", "body": "how it begins, once it left",
                       "state": "queued | sent | failed | unknown", "reason": "why it did not leave", "at": "seconds since 1970"}}


def orders(live) -> list[dict]:
    """The last orders he said yes to, each with how it stands. One that ended by his word is still not known to have arrived. What was sent
    again is the same order, and stands as its second try: with a name of its own, the first was owed for ever."""
    by: dict[str, dict[str, dict]] = {}
    for it in sends.those(live):
        if it["state"] != O.PREPARED and (it["state"] != O.CANCELLED or it["error"]):
            ref = _ref(live, it)
            by[ref] = {**by.pop(ref, {}), it["again"] or it["id"]: it}
    return [_order(live, ref, list(its.values())) for ref, its in list(by.items())[-KEPT:]]


def _ref(live, it: dict) -> str:
    """The name of its order: of one sent again, the first one's."""
    return live.rows.outbox.read(it["again"])["ord"] if it["again"] else it["ord"]


def _order(live, ref: str, its: list[dict]) -> dict:
    states = {_stands(it) for it in its}
    why = next((it["error"] for it in its if _stands(it) == "failed"), "")
    state = next(s for s in ("queued", "failed", "unknown", "sent") if s in states)
    # an end that says no state is looked for by these: with them on one that did not leave, he heard «done, I checked it»; without the
    # text on one that did, «I could not check it»
    by, first = sends.road(its[0]), its[0]["part"]
    known = {"subject": by.what(first) or sends.named(live, its[0]), "to": ", ".join(a for it in its for a in by.who(it["part"])), "body": by.text(first)[:TEXT]}
    known = known if state == "sent" else dict.fromkeys(known, "")
    return {"ref": ref, **known, "at": its[0]["at"], "state": state,
            "reason": live.in_words(f"why_{why}") if sends.has_words(why) else live.in_words("may_have_left") if "unknown" in states else ""}


def _stands(it: dict) -> str:
    """`unknown` ends the task that sent it: left open, it took for itself what he then said about that mail."""
    if it["state"] in (O.RESERVED, O.RECORDED):
        return "queued"
    if it["state"] in (O.ACCEPTED, O.VERIFIED) or it["state"] == O.CANCELLED and it["error"] == O.NOT_NEEDED:
        return "sent"
    return "failed" if it["state"] in (O.REJECTED, O.CANCELLED) else "unknown"      # a state that is not here is never one that left


# ── before he is asked ───────────────────────────────────────────────────────────────────────────────────────────────

def would(live, action: str, payload: dict) -> tuple[list[dict], dict | None]:
    """What would leave by this call, each `{id, op, part, digest}`, or why nothing would: then he is not asked for nothing."""
    those, refused = _shown(live, action, payload) if SHOWN in payload else _one(live, payload) if action == AGAIN else _new(live, action, payload)
    if refused:
        return [], refused
    if why := next((w for it in those if (w := sends.cannot(live, it))), ""):
        return [], {"ok": False, "error": why, "message": live.in_words(f"why_{why}")}
    return those, None


def _new(live, action: str, payload: dict) -> tuple[list[dict], dict | None]:
    calls, refused = live.calls(action, payload)
    if refused:
        return [], refused
    got = live.widget.trial(action, calls[0], live.now())[0]
    if "send" not in got:
        return [], live.said(got)
    parts, refused = sends.shaped(live, action, got["send"])
    via = sends.goes_by(live, action)[0]
    return [{"id": "", "via": via, "op": op, "part": body, "digest": O.digest(op, body)} for op, body in parts], refused and live.said(refused)


def _one(live, payload: dict) -> tuple[list[dict], dict | None]:
    """The one in doubt he wants again."""
    ids, refused = doubts.meant(live, payload)
    if refused:
        return [], refused
    if len(ids) > 1:
        return [], live.which(doubts.OUTBOX, [r for r in doubts.rows(live) if r["id"] in ids], True)
    return _may_again(live, live.rows.outbox.read(ids[0]))


def _may_again(live, it: dict) -> tuple[list[dict], dict | None]:
    if it["state"] != O.UNCERTAIN:                      # it was found in Sent, or ended, between his order and his yes
        no = "sent_not_again" if it["state"] == O.ACCEPTED else "none_in_doubt"
        return [], {"ok": False, "error": no, "message": live.in_words(no, what=sends.named(live, it), who=sends.reaches(it))}
    if not doubts.once_more(live, it):
        no = "on_its_way" if sends._repeated(live, it, O.RECORDED) else "only_once"
        return [], {"ok": False, "error": no, "message": live.in_words(no)}
    from nucleo import consent
    if consent.class_policy(_kind(it["via"], it["op"])) == "never":    # his rule against sending is one against sending it twice
        return [], {"ok": False, "error": "held", "message": live.in_words("why_held")}
    return [it], None


def _shown(live, action: str, payload: dict) -> tuple[list[dict], dict | None]:
    """What he was shown, as long as it is still that. One in doubt was shown to be sent again."""
    those = [(live.rows.outbox.read(str(id)), digest) for id, digest in payload[SHOWN]]
    if not those or any(not it or it["inst"] != live.inner or it["digest"] != digest for it, digest in those):
        return [], _changed(live)
    its = [it for it, _ in those]
    if action == AGAIN:
        return _may_again(live, its[0])
    return (its, None) if all(it["state"] == O.PREPARED for it in its) else ([], _changed(live))


def _changed(live) -> dict:
    return {"ok": False, "error": "not_as_shown", "message": live.in_words("not_as_shown")}


def _kind(family: str, op: str) -> str:
    return catalog.CONNECTORS[family]["sends"][op]["kind"]


def _twin(live, those: list[dict]) -> bool:
    """Is one of these to the same people and about the same as one nobody knows about. «Send it again» was also ordered as a new mail,
    and he was not told that it may arrive twice."""
    doubted = [sends.road(it).alike(it["part"]) for it in sends.those(live, O.UNCERTAIN)]
    return any(sends.road(it).alike(it["part"]) in doubted for it in those)


def kind(live, action: str, payload: dict) -> str:
    """The name his standing rules hang on: the connector's own."""
    those, _ = would(live, action, payload)
    by = (those[0]["via"], those[0]["op"]) if those else sends.goes_by(live, action if action != AGAIN else next(a for a in live.man["acts"] if leaves(live, a)))
    own = _kind(*by)
    return own if action != AGAIN and not _twin(live, those) else TWICE + own.partition("@")[2]


def values(live, action: str, payload: dict) -> dict:
    """The one question, whole, and who it reaches; nothing when nothing would leave. What it says is what `bound` ties his yes to."""
    those, refused = would(live, action, payload)
    live.asked[_call(live, action, payload)] = [it["digest"] for it in those]
    while len(live.asked) > KEPT:
        live.asked.pop(next(iter(live.asked)))
    if refused:
        return {}
    who = [a for it in those for a in sends.road(it).who(it["part"])]
    if action == AGAIN:
        ask = live.in_words("ask_again", mails=sends._mails(live, those))
    else:
        ask = live.in_words("ask_send" if len(those) == 1 else "ask_send_each", mails="; ".join(_says(live, it) for it in those))
        ask = f"{live.in_words('like_one_in_doubt')} {ask}" if _twin(live, those) else ask
    return {"ask": ask, "item": sends._mails(live, those), "who": ", ".join(who), "text": "\n".join(sends.road(it).text(it["part"]) for it in those)}


def _call(live, action: str, payload: dict) -> str:
    """One call by its own fields, without what the core adds to it on its way."""
    names = [doubts.KEY] if action == AGAIN else live.man["acts"][action].get("in", {})
    return json.dumps([action, {n: payload.get(n) for n in names}], sort_keys=True, default=str)


def _says(live, it: dict) -> str:
    """One mail as he is asked about it: everybody it reaches, its files by name, and how it begins."""
    from widgets.confirm_gate import SPOKEN_TEXT
    by, body = sends.road(it), it["part"]
    text, cc = " ".join(by.text(body).split()), by.copies(body)
    names = [live.rows.blobs.handle(live.inner, b)["name"] for b in by.files(body)]
    said = live.in_words("a_mail_says", what=sends.named(live, it) or live.in_words("no_subject"), who=", ".join(map(sends._short, by.to(body))),
                         text=text[:SPOKEN_TEXT] + "…" * (len(text) > SPOKEN_TEXT))
    copies = live.in_words("a_mail_copies", who=", ".join(map(sends._short, cc))) if cc else ""
    copies += live.in_words("a_mail_elsewhere") if by.about(body).get("elsewhere") else ""
    return said + copies + (live.in_words("a_mail_files", files=", ".join(names)) if names else "") + (live.in_words("a_mail_carried", n=str(n)) if (n := by.carried(body)) else "")


def bound(live, action: str, payload: dict, review: bool = False) -> dict:
    """The call his yes will run. A `review` keeps nothing: it only wants to know what would leave, and says it alike before his yes and
    after it. Said in two ways, the core took the call he had said yes to for another, and it did not leave."""
    if SHOWN in payload and not review:
        return payload
    those, refused = would(live, action, payload)
    if refused:
        if review:
            raise ValueError(refused["error"])
        return payload
    if review:
        return {**{k: v for k, v in payload.items() if k != SHOWN}, "_delivery": [it["digest"] for it in those]}
    asked = live.asked.get(_call(live, action, payload), [])                                  # had it changed since the question, his yes would be for something else
    ids = [it["id"] for it in those] if action == AGAIN else sends.prepare(live, action, live.calls(action, payload)[0][0], live.rows.mint())[0]
    return {**payload, SHOWN: [list(p) for p in zip(ids, asked)] if len(ids) == len(asked) else []}


# ── his yes ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def go(live, action: str, payload: dict) -> dict:
    """What he was shown leaves, once. With no question before it, because his own rule lets it go, it is prepared here."""
    lane = door.stamped(payload.get("_lane"))
    if why := door.check(f"{live.inner}:{action}", lane):
        return {"ok": False, "error": "held", "held": why, "message": live.in_words("why_held")}
    those, refused = would(live, action, payload)
    if refused:
        return refused
    box, now, order = live.rows.outbox, live.now(), live.rows.mint()
    if action == AGAIN:
        if SHOWN not in payload:
            return {"ok": False, "error": "not_told", "message": live.in_words("ask_again", mails=sends._mails(live, those))}
        ids = [box.again(those[0]["id"], order, now)]
    elif SHOWN in payload:
        ids = [it["id"] for it in those]
    elif _twin(live, those):
        return {"ok": False, "error": "not_told", "message": live.in_words("like_one_in_doubt")}
    else:
        ids, got = sends.prepare(live, action, live.calls(action, payload)[0][0], order)
        if not ids:
            return live.said(got)
    whys = [sends.leave(live, id, lane, in_task=True) if box.reserve(id, it["digest"], now) else "not_waiting" for id, it in zip(ids, those)]
    if all(whys):
        return {"ok": False, "error": whys[0], "message": live.in_words(f"why_{whys[0]}" if sends.has_words(whys[0]) else "not_as_shown")}
    live.settle()
    return {"ok": True, "ref": _ref(live, box.read(ids[0])), "n": whys.count(""), "did": "handed to his mail server; whether it left is known when it answers"}
