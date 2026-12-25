"""The parts of a widget on their way out by the one door of the engine (`connectors/exit`), and what came back of each.

Only new mails so far. He hears from here how each ended when it was not plainly well, and whoever heard a doubt hears its end. What a
server wrote stays in the log: the widget and he get one of those he has words for (`has_words`).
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
SHORT = 60                              # of a subject, or of a name, in what he hears
LOOKS = (15, 120, 900, 7200)            # when an unknown one is looked for in Sent, counted from when it was unknown
LOOK_FOR_S = 86400                      # a look that could not be made is not one of those, and is tried again until he is asked, this long after
_missed: dict[str, tuple[int, int]] = {}    # part → when it may be tried again, and how many could not be made
_heard: dict[str, object] = {}
_in_task: set[str] = set()              # parts of a task that waits for their end: if one does not leave, the task says so, not the host


def listen() -> None:
    """The connector's answers, on the topics every send is answered on."""
    import bus
    from connectors.messaging import ingest
    for topic in (ingest.TOPIC_MSG_OUT, ingest.TOPIC_SEND_FAILED):
        if topic not in _heard:
            _heard[topic] = bus.subscribe(topic)


def prepare(live, act: str, fields: dict, order: str) -> tuple[list[str], dict]:
    """The ids of the parts of a `send` act, and its answer when it gives none: nothing has left, and each waits for his yes. A mail has
    his signature from here on, put by the host: what he is shown is what leaves."""
    spec, now = part(live.man, "acts", act), live.now()
    to = (spec["to"]["connector"], spec["to"]["op"])
    if to not in ROADS:
        return [], {"ok": False, "error": "no_road"}
    got = live.widget.act(act, fields, now, order)
    if "send" not in got:
        return [], got
    parts, refused = shaped(live, act, got["send"])
    if refused:
        return [], refused
    key, coll = id_field(spec)
    own = key and part(live.man, "data", "collections", coll).get("source", "own") == "own"
    ids = live.rows.outbox.prepare(live.inner, order, act, parts, now, str(fields[key] or "") if own else "")
    return ids, {"ok": bool(ids), **({} if ids else {"error": "already_sent"})}


def shaped(live, act: str, those: list[dict]) -> tuple[list[tuple[str, dict]], dict | None]:
    """The parts a widget gave, `(op, part)`, as the connector takes them and with his signature; or why they are not."""
    from connectors.email import config
    to = part(live.man, "acts", act)["to"]
    shape = catalog.CONNECTORS[to["connector"]]["sends"][to["op"]]["part"]
    try:
        parts = [fitted(shape, p, True, f"a part of `{act}`") for p in those]
    except ValueError as e:
        return [], {"ok": False, "error": "broken", "facts": {"why": str(e)}}
    return [(to["op"], {**p, "body": config.signed(p["body"])}) for p in parts], None


def cannot(live, body: dict) -> str:
    """Why this part could not leave now, as far as it is known here; '' when it could. Asked before he is, and again when it leaves."""
    from connectors.email import config, service
    mb = config.mailbox()
    if mb is None:
        return "no_account"
    if body["account"] and body["account"].casefold() != mb.address.casefold():
        return "other_account"
    if not all("@" in parseaddr(a)[1] for a in [*body["to"], *(body["cc"] or [])]):
        return "no_address"
    try:
        for blob in body["files"] or []:
            live.rows.blobs.read(live.inner, blob)
    except Refused:
        return "no_file"
    return "" if service.takes_orders() else "no_connection"


def leave(live, id: str, lane: str, in_task: bool = False) -> str:
    """A part he said yes to leaves, once. '' when it was handed to the connector; else why it did not, and it is cancelled.
    `in_task`: a task waits for its end, and says it if it does not leave."""
    from connectors import exit as door
    from connectors.email import config
    from connectors.messaging import ingest
    box, now = live.rows.outbox, live.now()
    it, mb = box.read(id), config.mailbox()
    if not it or it["state"] != O.RESERVED:
        return "not_waiting"
    if in_task:
        _in_task.add(id)
    why = cannot(live, it["part"])
    mark, mail = box.leaving(id) or ("", None)
    if not why and mail is None:
        mail, mark = _written(live, mb, it["part"])
        why = "" if mail else mark
    if why:
        box.cancel(id, now, why)
        _tell(live)
        return why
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
    """The mail, whole, as he was shown it."""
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
        mail, mark = mb.compose(", ".join(body["to"]), body["subject"], body["body"], cc=body["cc"], attachments=paths or None)
    if mail is None:
        logger.warning(f"widgets: a mail of {live.inner} could not be written: {mark}")
    return mail, mark if mail else "not_written"


def _from(mail: bytes) -> str:
    return str(BytesHeaderParser().parsebytes(mail)["From"])


# ── what came back ───────────────────────────────────────────────────────────────────────────────────────────────────

def answers() -> list[tuple[str, dict]]:
    """What the connector answered since the last time. Asked from the loop the topics are heard in."""
    return [(topic, heard.queue.get_nowait()) for topic, heard in _heard.items() for _ in range(heard.queue.qsize())]


def look(lives: list, came_back: list[tuple[str, dict]] = ()) -> int:
    """Now and then: the answers that came, a part that got none, and those nobody knows about, looked for in Sent. How many were told."""
    from connectors.messaging import ingest
    did = 0
    for topic, got in came_back:
        try:
            live = next((x for x in lives if got.get("ref") and x.rows.outbox.read(got["ref"])), None)
            if live is None:
                continue                                # an order of somebody else
            if topic == ingest.TOPIC_MSG_OUT:
                came(live, got["ref"], O.ACCEPTED, refused=got.get("refused") or ())
            else:
                unknown = got.get("code") == ingest.UNCERTAIN
                came(live, got["ref"], O.UNCERTAIN if unknown else O.REJECTED, reason=str(got.get("reason") or ""),
                     code=str(got.get("code") or ""))
        except Exception as e:  # noqa: BLE001 — they are out of the queue: one that fails never takes the others with it
            logger.warning(f"widgets: an answer to a part could not be taken ({type(e).__name__}: {e})")
    for live in lives:
        try:
            for it in live.rows.outbox.of(live.inner, O.RECORDED):
                if live.now() - it["at"] > LATE_S:
                    came(live, it["id"], O.UNCERTAIN)
            for it in live.rows.outbox.of(live.inner, O.UNCERTAIN):
                _sought(live, it)
            did += _tell(live) + _ask(live)
        except Exception as e:  # noqa: BLE001 — a widget that fails never keeps the others waiting
            logger.warning(f"widgets: what {live.inner} sent could not be looked at ({type(e).__name__}: {e})")
    return did


def has_words(why: str) -> bool:
    """Is it one of the reasons he is told by (`widgets.host.why_…`)? The widget reads the same ones."""
    from i18n import runtime
    return bool(runtime.text(f"widgets.host.why_{why}"))


def came(live, id: str, state: str, reason: str = "", refused=(), code: str = "") -> bool:
    """`code`: why it did not leave, by whoever tried. One answer, taken once: a late or a repeated one that changes nothing says nothing."""
    if reason:
        logger.warning(f"widgets: a part of {live.inner} ({state}): {reason[:300]}")
    why = "" if state != O.REJECTED else code if has_words(code) else "unknown"
    return live.rows.outbox.settle(id, state, live.now(), error=why, refused=refused)


def _sought(live, it: dict) -> bool:
    """One of the looks for an unknown part. A second try carries the mark of the first: the first is the one looked for. With no mailbox
    there is no look; one where Sent could not be read is made again after the next wait."""
    from connectors.email import config
    box, n, now = live.rows.outbox, it["looks"], live.now()
    when, missed = _missed.get(it["id"], (0, 0))
    if it["again"] or n >= len(LOOKS) or now < max(when, it["at"] + LOOKS[n]) or _repeated(live, it, O.RECORDED, O.ACCEPTED):
        return False
    mb = config.mailbox()
    if mb is None or it["part"]["account"] and it["part"]["account"].casefold() != mb.address.casefold():
        return False
    found = mb.was_sent(it["mark"])
    if found is None:
        _missed[it["id"]] = (now + LOOKS[min(n + missed + 1, len(LOOKS) - 1)], missed + 1)
        return False
    _missed.pop(it["id"], None)
    box.look(it["id"], n + 1)
    return box.looked(it["id"], found, now)


def _repeated(live, it: dict, *states: str) -> list[dict]:
    """The second tries of a part that are in one of those states."""
    return [p for p in live.rows.outbox.of(live.inner) if p["again"] == it["id"] and p["state"] in states]


def end(live, id: str, counted: bool) -> bool:
    """His word on one nobody knows about: `counted` as sent, or dropped."""
    done = live.rows.outbox.end(id, counted, live.now())
    _tell(live)
    return done


def _to_say(live, it: dict) -> list[str]:
    """What he has to hear of a part whose end is known. What he already heard of it is in `told`."""
    if it["state"] in (O.REJECTED, O.CANCELLED):        # one he heard a doubt about is said here all the same
        return ["not_sent"] if has_words(it["error"]) and (it["id"] not in _in_task or it["told"]) else []
    if it["state"] != O.ACCEPTED:
        return []
    doubted = it["told"] in (O.UNCERTAIN, O.ENDED) and not (it["again"] and live.rows.outbox.read(it["again"])["state"] == O.ACCEPTED)
    spared = any(p["error"] == O.NOT_NEEDED for p in _repeated(live, it, O.CANCELLED))
    return ["sent_but"] * bool(it["refused"]) + (["sent_not_again"] if spared else ["sent_after_all"] * (doubted and not it["refused"]))


def _tell(live) -> int:
    """Whatever ended or became uncertain and was not told, he and the widget are told, once: what is told is written down with it, so an
    engine that ends half way goes on from there. Those that became uncertain together are one sentence. How many there were."""
    box = live.rows.outbox
    those = box.untold(live.inner)
    for it in those:
        live.widget.deliver({"type": "part", "id": it["id"], "state": it["state"], "error": it["error"]}, live.now(), f"part:{it['id']}:{it['state']}")
    unknown = [it for it in those if it["state"] == O.UNCERTAIN]
    for it in those:
        if it not in unknown:
            _say(live, [it], it["state"], [_words(live, it, say) for say in _to_say(live, it)], lambda it=it: box.tell(it["id"], it["state"]))
    if unknown:
        _say(live, unknown, O.UNCERTAIN, [live.in_words("sent_unknown", mails=_mails(live, unknown))],
             lambda: [box.tell(it["id"], O.UNCERTAIN) for it in unknown])
    if those:
        live.settle()
    return len(those)


def _ask(live) -> int:
    """Those that were looked for the last time and not found, or could not be looked for in all that time: he is asked once, for all of
    them, what to do. Of a mail that was sent again he is asked once, by the first."""
    box = live.rows.outbox
    unknown = {it["id"]: it for it in box.of(live.inner, O.UNCERTAIN)}
    those = [it for it in unknown.values() if it["again"] not in unknown
             and (it["looks"] == len(LOOKS) or it["looks"] < len(LOOKS) and live.now() - it["at"] > LOOK_FOR_S)
             and not _repeated(live, it, O.RECORDED, O.ACCEPTED)]
    if not those:
        return 0
    once_more = not any(_repeated(live, it, O.PREPARED, O.RESERVED, O.UNCERTAIN, O.ENDED) for it in those)
    text = live.in_words("sent_not_found" if all(it["looked"] for it in those) else "sent_still_unknown", mails=_mails(live, those))
    ask = live.in_words(("ask_each" if len(those) > 1 else "ask_one") + ("" if once_more else "_ended"))
    _say(live, those, "asked", [f"{text} {ask}"], lambda: [box.look(it["id"], len(LOOKS) + 1) for it in those])
    live.settle()
    return len(those)


def _say(live, those: list[dict], what: str, texts: list[str], also) -> None:
    now = live.now()
    live.rows.commit(live.inner, f"told:{','.join(it['id'] for it in those)}:{what}", {},
                     [("host", {"key": what, "text": text, "urgency": "next", "at": now, "until": now + 86400, "ring": False}) for text in texts],
                     {"ok": True}, also=also)


def _words(live, it: dict, say: str) -> str:
    no = {parseaddr(a)[1].casefold() for a in it["refused"]}
    who = [a for a in _who(it) if parseaddr(a)[1].casefold() not in no]
    why = live.in_words(f"why_{it['error']}") if say == "not_sent" else ""
    return live.in_words(say, who=_few(who), no=_few(it["refused"]), what=_short(it["part"]["subject"]), why=why)


def _mails(live, those: list[dict], most: int = 3) -> str:
    """Each by its subject and who it is for, the first few."""
    some = [live.in_words("a_mail", what=_short(it["part"]["subject"]), who=_few(_who(it))) for it in those[:most]]
    return "; ".join(some) + (f" (+{len(those) - most})" if len(those) > most else "")


def _who(it: dict) -> list[str]:
    return [*it["part"]["to"], *(it["part"]["cc"] or [])]


def _short(text: str) -> str:
    """One line, and not a long one, of what somebody wrote."""
    text = " ".join(text.split())
    return text if len(text) <= SHORT else text[:SHORT - 1].rstrip() + "…"


def _few(who: list[str]) -> str:
    return ", ".join(map(_short, who[:3])) + (f" (+{len(who) - 3})" if len(who) > 3 else "")


def woke(lives: list) -> None:
    """At the engine's start: what was on its way when the one before ended may have left."""
    for live in lives:
        for it in live.rows.outbox.of(live.inner, O.RECORDED):
            came(live, it["id"], O.UNCERTAIN)
        for it in live.rows.outbox.of(live.inner, O.RESERVED):      # his yes was taken and it had not left
            live.rows.outbox.cancel(it["id"], live.now(), "unknown")
        _tell(live)
