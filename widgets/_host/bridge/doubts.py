"""His word on what was sent and nobody knows about: the acts the host puts in every widget that sends by one of its roads.

They are about rows of `_outbox`, as the present core reads them: those in doubt, each called by its subject, with who it was for. They
are offered while there is one, in the line of what is open for him. Nothing is sent here, nor is it ever said that one arrived.
"""
from __future__ import annotations

import time

from widgets._host import outbox as O
from widgets._host.bridge import sends

OUTBOX = "_outbox"
KEY = "id"
#: act → whether he counts it as sent, and what it is, for who chooses it. The reader of his words is given only the names: measured, his
#: «drop it» was read as this one 23 times in 25 by this name, and none in 10 by `give_up_on_send`
ENDS = {"count_as_sent": (True, "he counts as sent something nobody knows whether it left: nothing is sent now"),
        "discard_unconfirmed": (False, "he gives up on something nobody knows whether it left: it is not sent again, nor taken back; it deletes nothing")}


def road(act: dict) -> tuple[str, str]:
    to = act.get("to")
    return (to.get("connector", ""), to.get("op", "")) if isinstance(to, dict) else ("", "")


def sends_by_a_road(man: dict) -> bool:
    return any(a.get("effect") == "send" and road(a) in sends.ROADS for a in man["acts"].values())


def once_more(live, it: dict) -> bool:
    """It may still be sent again: that is done once."""
    return not it["again"] and not sends._repeated(live, it, O.PREPARED, O.RESERVED, O.RECORDED, O.UNCERTAIN, O.ENDED, O.ACCEPTED)


def there(inner: str) -> bool:
    """Is there one, by the copy the present core reads."""
    from widgets import store
    return bool((store.load(inner, {}) or {}).get(OUTBOX))


def acts(offered: bool) -> dict:
    """As the present core reads an act. With none in doubt they are not offered, and cost nothing in what each turn carries.
    A worker has none of his words of this moment, and nobody reads them for it: one that was told to delete a mail ended one in doubt."""
    return {n: {"direct": True, "confirm": False, "worker": False, "his_word": True, "hint": says, "desc": says.capitalize() + ".", "types": {KEY: "list"},
                "payload": {KEY: "optional: the name or the id of each one he named; if he named none, leave it out and the host asks"},
                "done_when": {"door": "answer", "reads": "the host says which it ended, or which there are"}, **({} if offered else {"row_verb": True})}
            for n, (_, says) in ENDS.items()}


def classes(change: str) -> dict:
    """A change of what is his: the present core reads his words before it runs one."""
    return {n: {"class": change, "collection": OUTBOX, "to": n} for n in (*ENDS, "send_again")}


def collection(inner: str) -> dict:
    return {"id": "id", "label": "what", "ops": ["list"], "prefix": inner[:3],
            "fields": {"what": "its subject", "who": "who it was for", "at": "seconds since 1970"}}


def rows(live) -> list[dict]:
    """Those in doubt, the oldest first. A second try is the same mail as its first, and ends with it; once it left, there is no doubt left."""
    those = {it["id"]: it for it in sends.those(live, O.UNCERTAIN)}
    return [{"id": i, "what": sends.named(live, it), "who": sends.reaches(it), "at": it["at"]} for i, it in those.items()
            if it["again"] not in those and not sends._repeated(live, it, O.ACCEPTED)]


def index(live, some: list[dict]) -> list[dict]:
    """Each by its subject, and `also` by its order: who sent it knows it by that."""
    return [{"also": live.rows.outbox.read(r["id"])["ord"], "id": r["id"], "field": KEY, "label": r["what"] or live.in_words("no_subject"), "no": n, "hint": r["who"]} for n, r in enumerate(some, 1)]


def waiting(live) -> list[dict]:
    """For the line of what is open for him, which is short: which one, that nobody knows about it, and the acts that end it."""
    those = rows(live)
    again = {r["id"]: ["send_again"] * once_more(live, live.rows.outbox.read(r["id"])) for r in those}
    def called(r):                                      # one about a letter would be all «reply to the one from…»: who it is for, and the day of that letter
        it = live.rows.outbox.read(r["id"])
        day = time.strftime(" %m-%d", time.localtime(at)) if (at := sends.road(it).about(it["part"]).get("at")) else ""
        return f"{r['who'][:20]}{day}" if day or not r["what"] else r["what"][:20]
    return [{"id": r["id"], "title": f"«{called(r)}» unknown if sent: {' | '.join([*ENDS, *again[r['id']]])}", "at": r["at"]} for r in those]


def meant(live, payload: dict) -> tuple[list[str], dict | None]:
    """Those he means, or the refusal: with none in doubt it says so; with several and none named, or one that is not there, it asks which."""
    some = {r["id"]: r for r in rows(live)}
    if not some:
        return [], {"ok": False, "error": "none_in_doubt", "message": live.in_words("none_in_doubt")}
    said = (payload or {}).get(KEY) or []
    said = [str(s).strip().removeprefix(f"{live.inner}:") for s in (said if isinstance(said, list) else [said]) if str(s).strip()]
    of = {s: [i for i in some if live.rows.outbox.read(i)["ord"] == s] for s in said}
    those = [of[s] or live.called(OUTBOX, s, some) for s in said] or [list(some)]
    if all(len(t) == 1 for t in those):
        return list(dict.fromkeys(t[0] for t in those)), None
    unclear = next(t for t in those if len(t) != 1)
    return [], live.which(OUTBOX, [some[i] for i in unclear or some], True)


def end(live, act: str, payload: dict) -> dict:
    """What it did is said by the host itself, each by its name: told by the model, one counted as sent was «sent». So one he did not mean is heard."""
    ids, refused = meant(live, payload)
    if refused:
        return refused
    ended = [it for i in ids if sends.end(live, i, ENDS[act][0]) and (it := live.rows.outbox.read(i))]
    if not ended:                                       # its second try is on its way this moment
        return {"ok": False, "error": "on_its_way", "message": live.in_words("on_its_way")}
    said = live.in_words(act, mails=sends._mails(live, ended, len(ended)))
    sends._say(live, ended, act, [said if len(ended) == len(ids) else f"{said} {live.in_words('on_its_way')}"], lambda: None)
    live.settle()
    return {"ok": True, "n": len(ended), "did": "ended by his word; nothing was sent now, and nobody knows whether it arrived. He is being told which"}
