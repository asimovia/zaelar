"""What an act changes in his own account and reaches nobody: a mail archived, put in the bin, marked. It is done and told, not asked.

Each is a part of the outbox, written before anything is touched, whose end is read from the mailbox. It never goes by `connectors/exit`,
and no rule of his about sending lets it go or holds it. He is asked for one thing: to put in the bin what could not be brought back.

Nothing a stranger wrote is in what the host says of them: each is named by its address and when it came. It says only what is known: with
no answer in `WAIT_S` it is under way, and he hears of it again only if it was not done.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Slow
from importlib import import_module

from loguru import logger

from widgets._host import catalog, outbox as O, schema as S
from widgets._host.bridge import mail, sends
from widgets._host.doors import fitted

#: `(family, op)` that change his account → the module of its connector that does it. `back` is the host's: no widget can name it
WAYS = {("email", op): "connectors.email.moves" for op in ("archive", "trash", "mark_read", "back")}
WAIT_S = 6                              # an act has 8 s
NAMES = 5                               # that are said one by one; the rest are counted
AGAIN = (15, 120, 900, 7200)            # when one whose answer never came is looked at; the last wait repeats
LOOK_FOR_S = 86400                      # and until when: then he hears that nobody knows
BACK_S = 60                             # for how long what the bin was found to hold is good: one order asks it several times
_does = ThreadPoolExecutor(max_workers=2, thread_name_prefix="widget-moves")
_doing: set[str] = set()                # parts on their way in this engine: nobody else looks at them


def _generated():
    from widgets._host.bridge import catalog as made    # it asks this module what each act is
    return made


def way(act: dict) -> tuple[str, str]:
    to = act.get("to")
    return (to.get("connector", ""), to.get("op", "")) if isinstance(to, dict) else ("", "")


def changes(man: dict, action: str) -> bool:
    act = man["acts"].get(action) or {}
    return act.get("effect") == "send" and way(act) in WAYS and way(act)[1] in catalog.CONNECTORS[way(act)[0]]["sends"]


def spec(act: dict) -> dict:
    """What the present core reads of it: done in its answer, and only the bin may have a question, which the widget's own count decides.
    A worker has none of his words of this moment, and may have just read what a stranger ordered: these are for his turn alone."""
    asks = {"confirm": True, "confirm_q": "{ask}"} if way(act)[1] == "trash" else {}
    return {"direct": True, "worker": False, "his_word": True, **asks, "done_when": {"door": "answer", "reads": "his mailbox says which it changed"}}


# ── which ones ───────────────────────────────────────────────────────────────────────────────────────────────────────

def meant(live, action: str, payload: dict) -> tuple[dict, list[str], dict | None]:
    """`(the fields of the call, the rows it is about, the refusal)`. Each he named has to be one row: a name that several have goes back to
    who chose it, with the rows and their ids, and he is not asked."""
    act = live.man["acts"][action]
    key, coll, many = _generated().row_field(act)
    payload = dict(payload or {})
    said = payload.get(key) if many or payload.get(key) is not None else payload.get(_generated().ref_key(live.man, coll)[0])
    said = [str(s).strip() for s in (said if isinstance(said, list) else [said]) if s is not None and str(s).strip()]
    rows = live.rows_of(coll)
    rows = {**live.rows.letters.rows(live.inner, mail.account(), said), **rows}
    each = {s: live.called(coll, s, rows) for s in said}
    unclear = [i for those in each.values() if len(those) != 1 for i in those]
    if not said or any(len(those) != 1 for those in each.values()):
        some = live.index(coll, [rows[i] for i in unclear] or list(rows.values()))
        from nucleo import untrusted
        untrusted.seen()                                # their names are in what is answered
        return {}, [], {"ok": False, "error": "which_rows", "why": f"nothing was changed, and he is not asked: call again with the `id` of each in `{key}`",
                        "options": [f"{r['id']}: {r['label']} ({r['hint']})" for r in some[-20:]]}
    ids = list(dict.fromkeys(those[0] for those in each.values()))
    from widgets._host.bridge.installed import _read
    fields = {n: _read(S.type_of(t), payload.get(n)) for n, t in act.get("in", {}).items()}
    return {**fields, key: ids if many else ids[0]}, ids, None


def refused(live, action: str, payload: dict) -> dict | None:
    fields, _, no = meant(live, action, payload)
    if no:
        return no
    got = live.widget.trial(action, fields, live.now())[0]
    return None if "send" in got else live.said(got)


def bound(live, action: str, payload: dict) -> dict:
    """The call, with the rows it is about: his yes is for those."""
    fields, _, no = meant(live, action, payload)
    return dict(payload or {}) if no else {**(payload or {}), **{k: v for k, v in fields.items() if v is not None}}


def lost(live, action: str, payload: dict) -> list[str]:
    """Of the rows it is about, those that could not be brought back. Only the bin has any."""
    if way(live.man["acts"][action])[1] != "trash":
        return []
    ids = meant(live, action, payload)[1]
    now = time.monotonic()
    known = live.back = {i: at for i, at in live.back.items() if now - at < BACK_S}
    ask = [i for i in ids if i not in known]
    if ask:
        from connectors.email import config
        mb = config.mailbox()
        places = {i: live.rows.letters.place(live.inner, mail.account(), i) for i in ask}
        there = [i for i in ask if places[i]]
        try:
            can = _does.submit(import_module(WAYS["email", "trash"]).comes_back, mb, [places[i] for i in there]).result(WAIT_S) if mb and there else []
        except Slow:
            can = []
        known.update({i: now for i, yes in zip(there, can) if yes})
    return [i for i in ids if i not in known]


def radius(live, action: str, payload: dict) -> int | None:
    """How far it reaches, as the present core counts before it asks: one thing when nothing of it would be lost, however many they are."""
    if meant(live, action, payload)[2]:
        return 1                                        # nothing would be done: its refusal says why
    gone = lost(live, action, payload)
    return max(2, len(gone)) if gone else 1


def question(live, action: str, payload: dict) -> dict:
    """His one question: each that would be gone for good, by its address and when it came."""
    ids, gone = meant(live, action, payload)[1], lost(live, action, payload)
    if not gone:
        return {}
    named = names(live, gone)
    others = len(ids) - len(gone)
    return {"ask": live.in_words("ask_bin", mails=named) + (" " + live.in_words("ask_bin_others", n=str(others)) if others else ""), "item": named}


def names(live, ids: list[str]) -> str:
    return _few(list(_named(live, ids).values()))


def _named(live, ids: list[str]) -> dict[str, str]:
    return {i: _name(live, row) for i, row in live.rows.letters.rows(live.inner, mail.account(), ids).items()}


def _few(said: list[str]) -> str:
    return "; ".join(said[:NAMES]) + (f" (+{len(said) - NAMES})" if len(said) > NAMES else "")


def _name(live, row: dict) -> str:
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["at"])) if row["at"] else ""
    return live.in_words("a_letter", who=sends._short(row["from"]), when=when).strip()


# ── his order ────────────────────────────────────────────────────────────────────────────────────────────────────────

def go(live, action: str, payload: dict) -> dict:
    fields, ids, no = meant(live, action, payload)
    if no:
        return no
    now, order, to = live.now(), live.rows.mint(), way(live.man["acts"][action])
    got = live.widget.act(action, fields, now, order)
    if "send" not in got:
        return live.said(got)
    try:
        parts = [fitted(catalog.CONNECTORS[to[0]]["sends"][to[1]]["part"], p, True, f"a part of `{action}`") for p in got["send"]]
    except ValueError as e:
        return live.said({"ok": False, "error": "broken", "facts": {"why": str(e)}})
    answer = _do(live, action, order, to, parts)
    if any(it["state"] in (O.ACCEPTED, O.RECORDED) for it in live.rows.outbox.of_order(live.inner, order)):     # with nothing changed, `undo` is of the one before
        live.rows.outside(live.inner, order, action)
    return answer


def undo(live, order: str) -> dict | None:
    """The opposite of an order that changed his account, of what it did change, from where each is now; None when that order was not one of
    these. One he has moved since is no longer where it was left, and stays where he put it."""
    its = [it for it in live.rows.outbox.of_order(live.inner, order) if (it["via"], it["op"]) in WAYS]
    if not its:
        return None
    did = [it for it in its if it["state"] in (O.ACCEPTED, O.RECORDED)]
    back = [b for it in did if it["state"] == O.ACCEPTED and (b := _opposite(live, it))]
    if not back:
        return {"ok": False, "error": "nothing_to_undo", **({"message": live.in_words("not_where_left")} if did else {})}
    got = _do(live, its[0]["act"], live.rows.mint(), (its[0]["via"], back[0][0]), [part for _, part in back])
    left = len(did) - len(back)
    # told what the order had been («takes letters out»), it said that it had done that
    return {**got, **({} if got.get("under_way") else {"did": live.in_words("as_before")}), **({"not_where_left": left} if left else {})} if got["ok"] else got


def _opposite(live, it: dict) -> tuple[str, dict] | None:
    mark, ref = json.loads(it["mark"]), it["part"]["ref"]
    at = live.rows.letters.place(live.inner, mail.account(), ref)
    if at and "read" in mark:
        return "mark_read", {"ref": ref, "read": not mark["read"]}
    there = at and (at[0] == mark["to"] if mark["to"] else at[0] != mark["from"][0])
    return ("back", {"ref": ref, "to": mark["from"][0]}) if there else None


def _do(live, act: str, order: str, to: tuple[str, str], parts: list[dict]) -> dict:
    """The parts, written down and done. What he is told is counted from what the mailbox answered."""
    box, now = live.rows.outbox, live.now()
    ids = box.prepare(live.inner, order, act, [(to[1], p) for p in parts], now, via=to[0])
    for id in ids:
        box.reserve(id, box.read(id)["digest"], now)
        _doing.add(id)
    called = _named(live, [p["ref"] for p in parts])    # before: one that goes nobody knows where has no row left
    job = _does.submit(_run, live, to, ids, parts)
    try:
        ended = job.result(WAIT_S)
    except Slow:
        return {"ok": True, "under_way": len(ids), "did": live.in_words("under_way")}
    except Exception as e:  # noqa: BLE001 — what was written of each says how it stands
        logger.warning(f"widgets: an order of {live.inner} on his mailbox broke ({type(e).__name__}: {e})")
        ended = [{"ok": None, "why": ""}] * len(ids)
    for id in ids:
        if (it := box.read(id))["state"] in (O.REJECTED, O.CANCELLED, O.ACCEPTED):      # he hears it in this answer
            box.tell(id, it["state"])
    done = [p["ref"] for p, e in zip(parts, ended) if e["ok"]]
    whys = [e["why"] for e in ended if e["ok"] is False]
    waits = sum(e["ok"] is None for e in ended)
    if not done and not waits:
        return {"ok": False, "error": whys[0], "message": _why(live, whys[0])}
    return {"ok": True, "n": len(done), **({"which": said} if (said := _few([called[i] for i in done if i in called])) else {}), **({"not_done": len(whys), "why_not": _why(live, whys[0])} if whys else {}),
            **({"under_way": waits, "did": live.in_words("under_way")} if waits else {}),
            **({"already": n} if (n := sum(bool(e.get("same")) for e in ended)) else {})}


def _why(live, why: str) -> str:
    return live.in_words(f"why_{why}" if sends.has_words(why) else "why_mail_refused")


def _run(live, to: tuple[str, str], ids: list[str], parts: list[dict]) -> list[dict]:
    """In a thread of its own: it ends by itself, also when nobody waits for it any more."""
    from connectors.email import config
    from connectors.messaging import ingest
    box = live.rows.outbox
    ended: list[dict] = [{"ok": False, "why": "mail_no_account"}] * len(ids)
    try:
        mb = config.mailbox() if mail.account() else None
        whose = ingest.account_ref(mail.FAMILY, mb.address) if mb else ""
        places = [mb and live.rows.letters.place(live.inner, whose, p["ref"]) for p in parts]
        there = [n for n, at in enumerate(places) if at]
        if mb:
            ended = [{"ok": False, "why": "mail_gone"}] * len(ids)
            items = [{**parts[n], "at": list(places[n])} for n in there]
            got = import_module(WAYS[to]).run(mb, to[1], items, lambda i, mark: box.record(ids[there[i]], json.dumps({**mark, "part": ids[there[i]]}), live.now())) if there else []
            for n, e in zip(there, got):
                ended[n] = e
        for id, p, e in zip(ids, parts, ended):
            _ended(live, id, p, e)
    finally:
        _doing.difference_update(ids)
    return ended


def _ended(live, id: str, body: dict, e: dict) -> None:
    box, now = live.rows.outbox, live.now()
    if e["ok"] is None:
        return
    if box.read(id)["state"] == O.RESERVED:             # nothing was touched: it was so already, or it could not be
        box.cancel(id, now, "already" if e["ok"] else e["why"])
        return
    box.settle(id, O.ACCEPTED if e["ok"] else O.REJECTED, now, error=e["why"])
    if e["ok"]:
        live.rows.letters.moved(live.inner, [(body["ref"], e["at"], not body["read"] if "read" in body else None)], now)


# ── what nobody was waiting for ──────────────────────────────────────────────────────────────────────────────────────

def look(lives: list) -> int:
    """Now and then: one whose answer never came is looked at in the mailbox, and he hears of those that were not done after he was told that
    they were under way."""
    did = 0
    for live in lives:
        try:
            for it in _its(live, O.RECORDED):
                _looked(live, it)
            did += _tell(live)
        except Exception as e:  # noqa: BLE001 — a widget that fails never keeps the others waiting
            logger.warning(f"widgets: what {live.inner} changed in his mailbox could not be looked at ({type(e).__name__}: {e})")
    return did


def woke(lives: list) -> None:
    """At the engine's start: what had not been touched yet is not, and he hears it."""
    for live in lives:
        for it in _its(live, O.RESERVED):
            live.rows.outbox.cancel(it["id"], live.now(), "mail_cut")
    look(lives)


def _its(live, state: str) -> list[dict]:
    return [it for it in live.rows.outbox.of(live.inner, state) if (it["via"], it["op"]) in WAYS and it["id"] not in _doing]


def _looked(live, it: dict) -> None:
    box, now, n = live.rows.outbox, live.now(), it["looks"]
    if now < it["at"] + sum(AGAIN[:n + 1]) + AGAIN[-1] * max(0, n + 1 - len(AGAIN)):
        return
    from connectors.email import config
    mb, at = config.mailbox(), live.rows.letters.place(live.inner, mail.account(), it["part"]["ref"])
    box.look(it["id"], n + 1)
    if mb and at:                                       # of another mailbox nothing is asked: its rows are no more
        _ended(live, it["id"], it["part"], import_module(WAYS[it["via"], it["op"]]).after(mb, json.loads(it["mark"])))
    if now - it["at"] > LOOK_FOR_S and box.read(it["id"])["state"] == O.RECORDED:
        box.settle(it["id"], O.UNCERTAIN, now)


def _tell(live) -> int:
    box = live.rows.outbox
    those = [it for it in box.untold(live.inner) if (it["via"], it["op"]) in WAYS and it["id"] not in _doing]
    for state in (O.REJECTED, O.CANCELLED, O.UNCERTAIN):
        its = [it for it in those if it["state"] == state and it["error"] != "already"]
        if its:
            named = names(live, [it["part"]["ref"] for it in its]) or live.in_words("n_letters", n=str(len(its)))
            text = live.in_words("move_unknown", mails=named) if state == O.UNCERTAIN else live.in_words("not_moved", mails=named, why=_why(live, its[0]["error"]))
            sends._say(live, its, f"moves:{state}", [text], lambda its=its, s=state: [box.tell(it["id"], s) for it in its])
    for it in those:
        box.tell(it["id"], it["state"])
    if those:
        live.settle()
    return len(those)
