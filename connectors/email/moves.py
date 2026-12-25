"""His mailbox changed by its places: a mail archived, put in the bin, taken back to where it was, or marked as read or not.

A place is `(folder, validity, uid)`: a number names a mail only in its folder and while that folder keeps its numbering, so both are
looked at before anything is touched. Each mail is told on its own. `note(i, mark)` is called right before the i-th is touched: what is
in the mark is all that `after` needs to know, with another engine, what became of one whose answer never came.

A `Message-ID` is written by whoever sends the mail. It says where one went only when a single mail there bears it, and its sender, its
subject and its date are the same.
"""
from __future__ import annotations

import logging

from connectors.email import folders
from connectors.email.mailbox.dispose import CANNOT_MOVE, NO_BIN, _can, _found

_log = logging.getLogger("zaelar.email.moves")
SEEN = "\\Seen"
GONE, REFUSED, NO_ARCHIVE, CUT = "mail_gone", "mail_refused", "mail_no_archive", "mail_cut"
FOLLOW_MOST = 20                        # of those that left where they were, how many are looked for elsewhere in one pass, by who asks


def _open(im, folder: str, readonly: bool = False) -> int | None:
    """The epoch of a folder, now selected; None when it cannot be."""
    if any(c in '"\\' or not c.isprintable() for c in folder) or im.select(f'"{folder}"', readonly=readonly)[0] != "OK":
        return None
    return folders.epoch(im)


def _is(from_: str, subject: str, at) -> list:
    """What tells one mail from another that bears its id, as it stays when somebody kept it on one line, cut."""
    return [*(" ".join("".join(c if c.isprintable() else " " for c in str(t)).split())[:300] for t in (from_, subject)), int(at or 0)]


def _of(row: dict) -> list:
    return _is(row["from"], row["subject"], row.get("ts"))


def _named(im, attribute: str) -> str:
    from connectors.email.mailbox import Mailbox
    return next((name for attrs, name in Mailbox._folders(im) if attribute in attrs), "")


def _same(im, folder: str, mark: dict) -> list | None:
    """Where in that folder the mail of the mark is, if one there is it and no other bears its id."""
    epoch = _open(im, folder, readonly=True) if mark["mid"] else None
    uids = _found(im, mark["mid"]) if epoch else []
    rows = folders._fetch_rows(im, uids, by_uid=True) if len(uids) == 1 else []
    return [folder, epoch, int(uids[0])] if rows and _of(rows[0]) == _is(*mark["is"]) else None


def _went(im) -> list | None:
    """`[validity, uid]` where the last one moved or copied is now, as the server said (`COPYUID`, RFC 4315)."""
    said = (im.response("COPYUID")[1] or [None])[-1]
    parts = said.split() if isinstance(said, bytes) else []
    return [int(parts[0]), int(parts[2])] if len(parts) == 3 and parts[0].isdigit() and parts[2].isdigit() else None


def _take(mb, im, uid: str, mark: dict, can: set) -> tuple[str, list | None]:
    """Takes one out of the selected folder, to `mark["to"]` or, with none, only out of it. `(why not, [validity, uid] of it there)`.
    Raises when the line dies: then nobody knows yet."""
    to = mark["to"]
    im.response("COPYUID")                              # what is left of the one before
    if to and "MOVE" in can:
        ok = im.uid("MOVE", uid, f'"{to}"')[0] == "OK"
        return "" if ok else REFUSED, _went(im)
    if to and im.uid("COPY", uid, f'"{to}"')[0] != "OK":
        return REFUSED, None
    there = _went(im) if to else None
    if im.uid("STORE", uid, "+FLAGS", "(\\Deleted)")[0] == "OK" and im.uid("EXPUNGE", uid)[0] == "OK":
        return "", there
    return {"": REFUSED, None: ""}.get(why := mb._unmark(im, uid, mark["mid"], mark["from"][0]), why), there


def _no(why: str) -> dict:
    return {"ok": False, "why": why, "at": None}


def _to(mb, im, op: str, item: dict) -> str | None:
    """The folder it goes to; None when it only leaves the one it is in, as Gmail archives. Raises `LookupError` with the reason there is none."""
    if op == "back":
        return item["to"]
    to = mb._destination(im, op)
    if op == "archive" and to is None and item["at"][0].upper() != "INBOX":
        to = _named(im, "\\all")                        # out of any other folder than the INBOX is not to archive it
    if to == "" or op == "trash" and not to:
        raise LookupError(NO_ARCHIVE if op == "archive" else NO_BIN)
    return to


def run(mb, op: str, items: list[dict], note) -> list[dict]:
    """Each `{at, read?, to?}` changed: `{ok, why, at}`. `ok` None: it was on its way when the line died, and nobody could look. With `ok` and
    no `at`, it went and where it is now is not known. `same`: it was so already, and nothing was touched."""
    out: list[dict | None] = [None] * len(items)
    marks: dict[int, dict] = {}
    im = None
    try:
        im = mb._login()
        can = _can(im)
        ways = [(i["at"][0], i.get("to")) for i in items]
        for folder, way in dict.fromkeys(ways):
            those = [n for n, w in enumerate(ways) if w == (folder, way)]
            _in_one(mb, im, op, folder, those, items, can, note, out, marks)
        for n in _unplaced(out, marks):            # after all of them: looking in another folder closes this one
            out[n]["at"] = _same(im, marks[n]["to"] or _named(im, "\\all"), marks[n])
    except Exception as e:  # noqa: BLE001 — each is told what is known of it
        _log.warning(f"email moves: {op} was cut ({type(e).__name__})")
    finally:
        folders._leave(im)
    for n, got in enumerate(out):
        if got is None:
            out[n] = after(mb, marks[n]) if n in marks else _no("no_answer")
    return out


def _unplaced(out: list, marks: dict) -> list[int]:
    return [n for n, got in enumerate(out) if got and got["ok"] and got["at"] is None and "to" in marks.get(n, {})]


def _in_one(mb, im, op: str, folder: str, those: list[int], items: list[dict], can: set, note, out: list, marks: dict) -> None:
    try:
        to = None if op == "mark_read" else _to(mb, im, op, items[those[0]])
    except LookupError as e:
        for n in those:
            out[n] = _no(str(e))
        return
    if op != "mark_read" and folder == to:
        for n in those:
            out[n] = {"ok": True, "why": "", "at": items[n]["at"], "same": True}
        return
    if op != "mark_read" and "UIDPLUS" not in can and not (to and "MOVE" in can):
        for n in those:
            out[n] = _no(CANNOT_MOVE)
        return
    epoch = _open(im, folder)
    here = {int(r["uid"]): r for r in folders._fetch_rows(im, [items[n]["at"][2] for n in those], by_uid=True)} if epoch else {}
    for n in those:
        _, validity, uid = items[n]["at"]
        row = here.get(uid)
        if epoch is None or row is None or validity != epoch:
            out[n] = _no(GONE)
            continue
        mark = {"from": [folder, validity, uid], "mid": row["mid"], "is": _of(row)}
        if op == "mark_read":
            if row["seen"] == items[n]["read"]:
                out[n] = {"ok": True, "why": "", "at": items[n]["at"], "same": True}
                continue
            marks[n] = {**mark, "read": items[n]["read"]}
            note(n, marks[n])
            ok = im.uid("STORE", str(uid), "+FLAGS" if items[n]["read"] else "-FLAGS", f"({SEEN})")[0] == "OK"
            out[n] = {"ok": True, "why": "", "at": items[n]["at"]} if ok else _no(REFUSED)
            continue
        marks[n] = {**mark, "to": to}
        note(n, marks[n])
        why, there = _take(mb, im, str(uid), marks[n], can)
        out[n] = _no(why) if why else {"ok": True, "why": "", "at": [to, *there] if there else None}


def after(mb, mark: dict) -> dict:
    """What became of one whose answer never came, read from the mailbox. `ok` None when it could not be. One that was copied and not
    yet taken from where it was is taken now, and only it."""
    folder, validity, uid = mark["from"]
    unknown, im = {"ok": None, "why": "", "at": None}, None
    try:
        im = mb._login()
        epoch = _open(im, folder)
        if epoch != validity:
            return unknown                              # it was numbered again: its number says nothing now
        rows = folders._fetch_rows(im, [uid], by_uid=True)
        if "read" in mark:
            return _no(GONE) if not rows else {"ok": True, "why": "", "at": mark["from"]} if rows[0]["seen"] == mark["read"] else _no(CUT)
        there = _same(im, mark["to"] or _named(im, "\\all"), mark)
        if not rows:
            return {"ok": True, "why": "", "at": there}
        _open(im, folder)
        if mark["to"] and there and "MOVE" not in _can(im):
            why, _ = _take(mb, im, str(uid), {**mark, "to": None}, _can(im))
            return _no(why) if why else {"ok": True, "why": "", "at": there}
        im.uid("STORE", str(uid), "-FLAGS", "(\\Deleted)")
        return _no(CUT)
    except Exception as e:  # noqa: BLE001 — looked at again later
        _log.warning(f"email moves: what became of one could not be read ({type(e).__name__})")
        return unknown
    finally:
        folders._leave(im)


def comes_back(mb, places: list) -> list[bool]:
    """Before anything is moved: which of these could be brought back from the bin. There has to be one, and a way to know which of the
    mails in it this is: the server says it, or no other there bears its id. One that is no longer in its place moves nowhere, and is no loss.
    What could not be read is a no: then he is asked."""
    im, out = None, [False] * len(places)
    try:
        im = mb._login()
        can, bin_ = _can(im), mb._destination(im, "trash")
        if not bin_ or not can & {"MOVE", "UIDPLUS"}:
            return out
        mids = {}
        for folder in {p[0] for p in places}:
            if folder == bin_:                          # it is there already: nothing moves
                out = [o or p[0] == folder for o, p in zip(out, places)]
            elif epoch := _open(im, folder, readonly=True):
                rows = {int(r["uid"]): r["mid"] for r in folders._fetch_rows(im, [p[2] for p in places if p[0] == folder], by_uid=True)}
                mids.update({(folder, uid): mid for uid, mid in rows.items()})
                out = [o or p[0] == folder and (p[1] != epoch or p[2] not in rows) for o, p in zip(out, places)]
        _open(im, bin_, readonly=True)
        return [o or (p[0], p[2]) in mids and ("UIDPLUS" in can or bool(mids[p[0], p[2]]) and not _found(im, mids[p[0], p[2]]))
                for o, p in zip(out, places)]
    except Exception as e:  # noqa: BLE001
        _log.warning(f"email moves: whether a mail can come back could not be read ({type(e).__name__})")
        return [False] * len(places)
    finally:
        folders._leave(im)


def follow(mb, those: list[dict]) -> list[list | None]:
    """Where each of these went, `{mid, is}`, when it is no longer where it was: the archive or the bin, and only when it plainly is it."""
    im, out = None, [None] * len(those)
    try:
        im = mb._imap()
        places = dict.fromkeys(f for f in (mb._destination(im, "archive") or _named(im, "\\all"), mb._destination(im, "trash")) if f)
        for n, one in enumerate(those):
            out[n] = next((at for f in places if (at := _same(im, f, one))), None)
    except Exception as e:  # noqa: BLE001 — not followed: its row goes, as before
        _log.warning(f"email moves: what left was not followed ({type(e).__name__})")
    finally:
        folders._leave(im)
    return out
