"""The parts of a widget on their way out by the one door of the engine (`connectors/exit`), and what came back of each.

Only new mails so far. The connector says itself that a mail was refused; what only the host knows, he hears from here: that nobody
knows whether it left, that it left for some, or that it had left and was not sent again.
"""
from __future__ import annotations

import os
from email.parser import BytesHeaderParser
from email.utils import parseaddr
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

from widgets._host import catalog, outbox as O
from widgets._host.bridge.catalog import id_field
from widgets._host.ctx import Refused
from widgets._host.doors import fitted
from widgets._host.folder import part

ROADS = {("email", "send")}             # `(family, op)` that leave by here
LATE_S = 180                            # recorded this long ago and not a word: nobody knows
LOOKS = (15, 120, 900, 7200)            # when an unknown one is looked for in Sent, counted from when it was unknown
_looked: dict[str, int] = {}            # part → how many of those looks it has had
_heard: dict[str, object] = {}


def listen() -> None:
    """The connector's answers, on the topics every send is answered on."""
    import bus
    from connectors.messaging import ingest
    for topic in (ingest.TOPIC_MSG_OUT, ingest.TOPIC_SEND_FAILED):
        if topic not in _heard:
            _heard[topic] = bus.subscribe(topic)


def prepare(live, act: str, fields: dict, order: str) -> tuple[list[str], dict]:
    """The ids of the parts of a `send` act, and its answer when it gives none: nothing has left, and each waits for his yes."""
    spec, now = part(live.man, "acts", act), live.now()
    to = (spec["to"]["connector"], spec["to"]["op"])
    if to not in ROADS:
        return [], {"ok": False, "error": "no_road"}
    got = live.widget.act(act, fields, now, order)
    if "send" not in got:
        return [], got
    shape = catalog.CONNECTORS[to[0]]["sends"][to[1]]["part"]
    try:
        parts = [(to[1], fitted(shape, p, True, f"a part of `{act}`")) for p in got["send"]]
    except ValueError as e:
        return [], {"ok": False, "error": "broken", "facts": {"why": str(e)}}
    key, coll = id_field(spec)
    own = key and part(live.man, "data", "collections", coll).get("source", "own") == "own"
    ids = live.rows.outbox.prepare(live.inner, order, act, parts, now, str(fields[key] or "") if own else "")
    return ids, {"ok": bool(ids), **({} if ids else {"error": "already_sent"})}


def leave(live, id: str, lane: str) -> str:
    """A part he said yes to leaves, once. '' when it was handed to the connector; else why it did not, and it is cancelled."""
    from connectors import exit as door
    from connectors.email import config
    from connectors.messaging import ingest
    box, now = live.rows.outbox, live.now()
    it, mb = box.read(id), config.mailbox()
    if not it or it["state"] != O.RESERVED:
        return "not_waiting"
    why = "" if mb is not None else "no_account"
    mark, mail = box.leaving(id) or ("", None)
    if not why and mail is None:
        mail, mark = _written(live, mb, it["part"])
        why = "" if mail else mark
    if why:
        box.cancel(id, now)
        return _told(live, id, why)
    if not box.record(id, mark, now, mail):
        return "not_waiting"
    live.settle()
    door.leave(door.SEND, {"platform": it_is(it), "lane": lane, "ref": id, "to": ", ".join(it["part"]["to"]), "cc": it["part"]["cc"], "text": it["part"]["body"],
                           "subject": it["part"]["subject"], "accountId": ingest.account_ref("email", _from(mail)), "mid": mark, "mail": mail})
    return ""


def it_is(it: dict) -> str:
    """The family a part goes by."""
    return next(f for f, op in ROADS if op == it["op"])


def _written(live, mb, body: dict) -> tuple[bytes | None, str]:
    """The mail, whole, as he was shown it: the connector's signature is not added, since he did not see it."""
    if body["account"] and body["account"].casefold() != mb.address.casefold():
        return None, "other_account"
    with TemporaryDirectory() as folder:
        paths = []
        for n, blob in enumerate(body["files"] or []):
            try:
                data, name = live.rows.blobs.read(live.inner, blob), live.rows.blobs.handle(live.inner, blob)["name"]
            except Refused:
                return None, "no_file"
            place = Path(folder, str(n))
            place.mkdir()
            paths.append(str(place / (os.path.basename(name.replace("\\", "/")).strip(". ") or "file")))
            Path(paths[-1]).write_bytes(data)
        return mb.compose(", ".join(body["to"]), body["subject"], body["body"], cc=body["cc"], attachments=paths or None)


def _from(mail: bytes) -> str:
    return str(BytesHeaderParser().parsebytes(mail)["From"])


# ── what came back ───────────────────────────────────────────────────────────────────────────────────────────────────

def answers() -> list[tuple[str, dict]]:
    """What the connector answered since the last time. Asked from the loop the topics are heard in."""
    return [(topic, heard.queue.get_nowait()) for topic, heard in _heard.items() for _ in range(heard.queue.qsize())]


def look(lives: list, came_back: list[tuple[str, dict]] = ()) -> int:
    """Now and then: the answers that came, a part that got none, and those nobody knows about, looked for in Sent. How many moved."""
    from connectors.messaging import ingest
    did = 0
    for topic, got in came_back:
        live = next((x for x in lives if got.get("ref") and x.rows.outbox.read(got["ref"])), None)
        if live is None:
            continue                                    # an order of somebody else
        if topic == ingest.TOPIC_MSG_OUT:
            did += came(live, got["ref"], O.ACCEPTED, refused=got.get("refused") or ())
        else:
            unknown = got.get("code") == ingest.UNCERTAIN
            did += came(live, got["ref"], O.UNCERTAIN if unknown else O.REJECTED, error=got.get("reason") or "")
    for live in lives:
        try:
            for it in live.rows.outbox.of(live.inner, O.RECORDED):
                if live.now() - it["at"] > LATE_S:
                    did += came(live, it["id"], O.UNCERTAIN, error="no answer")
            for it in live.rows.outbox.of(live.inner, O.UNCERTAIN):
                did += _sought(live, it)
        except Exception as e:  # noqa: BLE001 — a widget that fails never keeps the others waiting
            logger.warning(f"widgets: what {live.inner} sent could not be looked at ({type(e).__name__}: {e})")
    return did


def came(live, id: str, state: str, error: str = "", refused=()) -> bool:
    """One answer, taken once: a late or a repeated one that changes nothing says nothing."""
    if not live.rows.outbox.settle(id, state, live.now(), error=str(error)[:300], refused=refused):
        return False
    said = "sent_unknown" if state == O.UNCERTAIN else "sent_but" if refused else ""
    _told(live, id, say=said)
    return True


def _sought(live, it: dict) -> bool:
    """One of the looks for an unknown part. A second try carries the mark of the first: the first is the one looked for."""
    from connectors.email import config
    n, now = _looked.get(it["id"], 0), live.now()
    if it["again"] or n >= len(LOOKS) or now - it["at"] < LOOKS[n]:
        return False
    _looked[it["id"]] = n + 1
    box, mb = live.rows.outbox, config.mailbox()
    if mb is None or it["part"]["account"] and it["part"]["account"].casefold() != mb.address.casefold():
        return False
    moved = _moved(live, lambda: box.looked(it["id"], mb.was_sent(it["mark"]), now))
    for other in moved:
        _told(live, other, say=("sent_not_again" if O.CANCELLED in moved.values() else "sent_after_all") if other == it["id"] else "")
    return bool(moved)


def _moved(live, what) -> dict[str, str]:
    """The parts that `what` left in another state, and which."""
    before = {p["id"]: p["state"] for p in live.rows.outbox.of(live.inner)}
    what()
    return {p["id"]: p["state"] for p in live.rows.outbox.of(live.inner) if before.get(p["id"]) != p["state"]}


def end(live, id: str, counted: bool) -> bool:
    """His word on one nobody knows about: `counted` as sent, or dropped."""
    moved = _moved(live, lambda: live.rows.outbox.end(id, counted, live.now()))
    for other in moved:
        _told(live, other)
    return bool(moved)


def _told(live, id: str, why: str = "", say: str = "") -> str:
    """The widget hears what became of a part, and he does too when there is something to `say`."""
    it, now = live.rows.outbox.read(id), live.now()
    if say:
        no = {parseaddr(a)[1].casefold() for a in it["refused"]}
        who = [a for a in (*it["part"]["to"], *(it["part"]["cc"] or [])) if parseaddr(a)[1].casefold() not in no]
        text = live.in_words(say, who=_few(who), no=_few(it["refused"]), what=it["part"]["subject"])
        live.rows.commit(live.inner, f"told:{id}:{say}", {}, [("host", {"key": say, "text": text, "urgency": "next", "at": now, "until": now + 86400, "ring": False})], {"ok": True})
    live.widget.deliver({"type": "part", "id": id, "state": it["state"], "error": why or it["error"]}, now, f"part:{id}:{it['state']}")
    live.settle()
    return why


def _few(who: list[str]) -> str:
    return ", ".join(who[:3]) + (f" (+{len(who) - 3})" if len(who) > 3 else "")


def woke(lives: list) -> None:
    """At the engine's start: what was on its way when the one before ended may have left."""
    for live in lives:
        for it in live.rows.outbox.of(live.inner, O.RECORDED):
            came(live, it["id"], O.UNCERTAIN, error="interrupted")
