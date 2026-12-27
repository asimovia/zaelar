"""A reply and a forward: what they take from the letter they are about, so that who orders one says only which letter and his words.

That letter was written by a stranger. It gives the addresses, the thread and what is forwarded; its subject is only written in the
mail that leaves, never said to him: it is `answers` that names one of these. The letter is read again when it is written, and is the same one or nothing leaves.
"""
from __future__ import annotations

import hashlib
import logging
import threading
from email import message_from_bytes
from email.utils import getaddresses, parsedate_to_datetime

from connectors.email import headers

SUBJECT = 300
KEPT_BYTES = 30_000_000                 # of the last letters read: one order asks for the same one several times
_kept: dict[tuple, bytes] = {}
_lock = threading.Lock()

_log = logging.getLogger("zaelar.email.answering")


def ready(op: str, body: dict, where) -> tuple[dict | None, str]:
    """The part with who it goes to and in what thread, or None and why not. `where`: the place of a letter by its `ref`."""
    from connectors.email import config
    mb = config.mailbox()
    if mb is None:
        return None, "no_account"
    raw = _whole(mb, where(body["ref"]))
    if raw is None:
        return None, "no_letter"
    msg = message_from_bytes(raw)
    said = _line(headers.decode_header_value(msg.get("Subject", "")))
    about = {"op": op, "from": headers.extract_email_address(msg.get("From", "")), "at": _at(msg), "is": hashlib.sha256(raw).hexdigest()}
    part = {"ref": body["ref"], "account": mb.address, "of": about}
    if op == "forward":
        files = len(_files(msg)) if body["files"] is not False else 0
        return {**part, "to": body["to"], "cc": None, "subject": _marked("Fwd: ", said, ("fwd:", "fw:")), "files": None,
                "body": config.signed(body["note"] or ""), "carried": files}, ""
    to, cc = _whom(msg, mb.address, bool(body["all"]))
    if not to:
        return None, "no_address"
    mid = _ids(msg, "Message-ID")[:1]
    before = _ids(msg, "References") or _ids(msg, "In-Reply-To")[:1]
    about["elsewhere"] = about["from"] not in [mb.address.casefold(), *map(str.casefold, to)]     # the letter chose the address: he is told
    return {**part, "to": to, "cc": cc or None, "subject": _marked("Re: ", said, ("re:",)), "files": body["files"],
            "body": config.signed(body["body"]), "thread": [*before, *mid] if mid else []}, ""


def forwarded(mb, body: dict, where) -> tuple[str, list] | None:
    """The words and the files of the letter that is forwarded; None when it is no longer the one he was asked about."""
    raw = _whole(mb, where(body["ref"]))
    if raw is None or hashlib.sha256(raw).hexdigest() != body["of"]["is"]:
        return None
    from i18n import runtime
    msg = message_from_bytes(raw)
    text = runtime.text("connectors.email.forwarded")
    for name in ("From", "Date", "To", "Subject"):
        text = text.replace("{" + name.lower() + "}", _line(headers.decode_header_value(msg.get(name, ""))))
    return f"{text}\n\n{(headers.extract_text_body(msg) or '').strip()}", _files(msg) if body["carried"] else []


def _whole(mb, place) -> bytes | None:
    """The letter at a place, as it came; None when it is not there. A number of one epoch is one letter for ever."""
    from connectors.email import folders
    from connectors.email.moves import _open
    if place is None:
        return None
    folder, validity, uid = place
    key = (mb.address, *place)
    with _lock:
        if key in _kept:
            return _kept[key]
    im = mb._imap()
    try:
        if _open(im, folder, readonly=True) != validity:
            return None
        got = im.uid("fetch", str(uid), "(FLAGS BODY.PEEK[])")[1]
    finally:
        folders._leave(im)
    raw = next((p[1] for p in got or [] if isinstance(p, tuple) and len(p) > 1), None)
    if raw is not None:
        with _lock:
            _kept[key] = raw
            while len(_kept) > 1 and sum(map(len, _kept.values())) > KEPT_BYTES:
                _kept.pop(next(iter(_kept)))
    return raw


def _whom(msg, me: str, everybody: bool) -> tuple[list[str], list[str]]:
    """Who a reply goes to, and its copies. One to a letter of his own goes to whom he wrote."""
    asked, wrote, went, copied = (_addresses(msg, n) for n in ("Reply-To", "From", "To", "Cc"))
    others = [a for a in went if a.casefold() != me.casefold()]
    his = [a.casefold() for a in wrote] == [me.casefold()]
    to = (others or went) if his else asked or wrote
    known = {me.casefold(), *(a.casefold() for a in to)}
    return to, [a for a in dict.fromkeys([*others, *copied]) if a.casefold() not in known] if everybody else []


def _addresses(msg, name: str) -> list[str]:
    """The addresses of a header, bare: a name that says another one is not read."""
    found = [a for _, a in getaddresses([str(h) for h in msg.get_all(name, [])])]
    return list({a.casefold(): a for a in found if "@" in a and a.isprintable() and " " not in a}.values())


def _ids(msg, name: str) -> list[str]:
    return [w for h in msg.get_all(name, []) for w in str(h).split() if w[0] == "<" and w[-1] == ">" and w.isprintable()]


def _files(msg) -> list:
    """The parts that are files, as they came. What is inside a letter that is itself a file goes with it."""
    if msg.get_content_type() == "message/rfc822" or msg.get_filename() or msg.get_content_disposition() == "attachment":
        for name in [n for n in msg.keys() if not n.casefold().startswith("content-")]:
            del msg[name]                               # a letter that is all one file is not sent on with its own headers
        return [msg]
    return [f for p in msg.get_payload() for f in _files(p)] if msg.is_multipart() else []


def _marked(mark: str, subject: str, already: tuple) -> str:
    return subject if subject.casefold().startswith(already) else f"{mark}{subject}"[:SUBJECT].strip()


def _line(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:SUBJECT]


def _at(msg) -> int:
    try:
        return int(parsedate_to_datetime(msg.get("Date", "")).timestamp())
    except (TypeError, ValueError, OverflowError) as e:
        _log.debug(f"email: a letter with no date that can be read ({type(e).__name__})")
        return 0
