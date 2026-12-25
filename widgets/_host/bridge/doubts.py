"""His word on what was sent and nobody knows about: the acts the host puts in every widget that sends by one of its roads.

They are about rows of `_outbox`, as the present core reads them: those in doubt, each called by its subject, with who it was for. Nothing
is sent here, nor is it ever said that one arrived.
"""
from __future__ import annotations

from widgets._host import outbox as O
from widgets._host.bridge import sends

OUTBOX = "_outbox"
KEY = "mail"
#: act → whether he counts it as sent, and what it is, for who chooses it
ENDS = {"count_as_sent": (True, "he counts as sent a mail nobody knows whether it left: nothing is sent now"),
        "drop_mail": (False, "he gives up a mail nobody knows whether it left: nothing is sent now, and it is not taken back")}


def sends_by_a_road(man: dict) -> bool:
    return any(a.get("effect") == "send" and (a["to"].get("connector"), a["to"].get("op")) in sends.ROADS
               for a in man["acts"].values() if isinstance(a.get("to"), dict))


def acts(inner: str) -> dict:
    """As the present core reads an act."""
    return {n: {"direct": True, "confirm": False, "hint": says, "desc": says.capitalize() + ".",
                "payload": {KEY: "its subject or its id, as the list of those in doubt gives it"}, "ref": {"key": KEY, "optional": True},
                "done_when": {"widget": inner, "collection": OUTBOX, "expect": "absent", "where": {"id": "{%s}" % KEY}}}
            for n, (_, says) in ENDS.items()}


def classes(change: str) -> dict:
    """A change of what is his: the present core reads his words before it runs one."""
    return {n: {"class": change, "collection": OUTBOX, "to": n} for n in ENDS}


COLLECTION = {"id": "id", "label": "what", "ops": ["list"], "fields": {"what": "its subject", "who": "who it was for"}}


def rows(live) -> list[dict]:
    """Those in doubt, the oldest first. A second try is the same mail as its first, and ends with it."""
    those = {it["id"]: it for it in live.rows.outbox.of(live.inner, O.UNCERTAIN)}
    return [{"id": i, "what": sends._short(it["part"]["subject"]), "who": sends._few(sends._who(it))} for i, it in those.items() if it["again"] not in those]


def index(live, some: list[dict]) -> list[dict]:
    return [{"id": r["id"], "field": KEY, "label": r["what"] or live.in_words("no_subject"), "no": n, "hint": r["who"]} for n, r in enumerate(some, 1)]


def meant(live, payload: dict) -> tuple[str, dict | None]:
    """The one he means, or the refusal: with none in doubt it says so; with several, or one he did not name, it asks which."""
    there = {r["id"]: r for r in rows(live)}
    if not there:
        return "", {"ok": False, "error": "none_in_doubt", "message": live.in_words("none_in_doubt")}
    said = str((payload or {}).get(KEY) or "").strip()
    those = live.called(OUTBOX, said, there) if said else list(there)
    if len(those) == 1:
        return those[0], None
    return "", live.which(OUTBOX, [there[i] for i in those or there], True)


def end(live, act: str, payload: dict) -> dict:
    id, refused = meant(live, payload)
    if refused:
        return refused
    it, counted = live.rows.outbox.read(id), ENDS[act][0]
    if not sends.end(live, id, counted):                # its second try is on its way this moment
        return {"ok": False, "error": "on_its_way", "message": live.in_words("on_its_way")}
    return {"ok": True, "did": "counted as sent by his word; whether it arrived is not known" if counted else
            "given up by his word; it may have left all the same", "what": sends._short(it["part"]["subject"])}
