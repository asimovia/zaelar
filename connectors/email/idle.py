"""IMAP IDLE (RFC 2177): the email connector LISTENS to its INBOX instead of polling it (operator 2026-12-11,
T-pulse-one-waker: the pulse is the one waker, and email is a listener).

`wait_change(mb)` holds one connection in IDLE on INBOX and returns the moment the server says the folder changed
(`EXISTS`, `EXPUNGE`, `FETCH`: mail arrived, left, or its flags moved), or when the renew window ends — RFC 2177 asks
a client to leave IDLE before 29 minutes, and a fresh login every window also takes a fresh OAuth token. A server
without IDLE answers `unsupported`. Blocking: the service runs it in a thread. The connection is never reused: a read
that timed out leaves the stream in doubt, so every return logs out (or drops the socket).
"""
from __future__ import annotations

import re
import socket

from loguru import logger

#: RFC 2177: a client re-issues IDLE at least every 29 minutes; this leaves margin.
RENEW_S = 25 * 60
#: How long ending an IDLE (`DONE` → its tagged answer) may take.
DONE_S = 30.0
_CHANGE = re.compile(rb"^\* \d+ (EXISTS|EXPUNGE|FETCH)\b", re.I)

CHANGED, RENEW, UNSUPPORTED = "changed", "renew", "unsupported"


def supports_idle(im) -> bool:
    typ, data = im.capability()
    caps = b" ".join(d for d in (data or []) if isinstance(d, bytes)).upper().split()
    return typ == "OK" and b"IDLE" in caps


def wait_change(mb, renew_s: float = RENEW_S, hold: dict | None = None, since: int | None = None) -> str:
    """Block until INBOX changes (`changed`), the window ends (`renew`), or say the server cannot (`unsupported`).
    `hold["sock"]` exposes the socket so a stop can close it from another thread. Raises when the line breaks.

    No gap between the caller's last read and the IDLE: mail that arrived in between is `changed` at once — the
    folder's `UIDNEXT` on SELECT is past `since` (its `UIDNEXT` when the caller last read, `uidnext_now`), or the
    server reports it before it confirms the IDLE. `UIDNEXT` against `UIDNEXT`, never against the highest UID held:
    UIDs have gaps (expunged, skipped), and a gap would read as new mail on every turn."""
    im = mb._login()
    try:
        if not supports_idle(im):
            return UNSUPPORTED
        im.select("INBOX", readonly=True)
        if since and _uidnext(im) > since:
            return CHANGED
        tag = im._new_tag()
        im.send(tag + b" IDLE\r\n")
        sock = im.socket()
        if hold is not None:
            hold["sock"] = sock
        sock.settimeout(DONE_S)
        early = False
        while True:                                # what the server reports before it confirms the IDLE counts too
            first = im.readline()
            if first.startswith(b"+"):
                break
            if not first.startswith(b"*"):
                raise OSError(f"IDLE refused: {first[:60]!r}")
            early = early or bool(_CHANGE.match(first))
        sock.settimeout(max(1.0, float(renew_s)))
        try:
            while not early:
                line = im.readline()
                if not line:
                    raise OSError("IMAP connection closed during IDLE")
                if _CHANGE.match(line):
                    break
        except (socket.timeout, TimeoutError):
            return RENEW                           # the window ended; the stream is dropped, never reused
        sock.settimeout(DONE_S)
        im.send(b"DONE\r\n")
        for _ in range(1000):                      # the tagged answer ends it; a closed line ends it too
            line = im.readline()
            if not line or line.startswith(tag):
                break
        return CHANGED
    finally:
        if hold is not None:
            hold.pop("sock", None)
        _drop(im)


def uidnext_now(mb) -> int | None:
    """INBOX's `UIDNEXT` now (STATUS, on the caller's IMAP session): recorded BEFORE a refresh reads, so whatever
    arrives after it is past it. None when the server does not say."""
    im = mb._imap()
    try:
        typ, data = im.status("INBOX", "(UIDNEXT)")
    finally:
        im.logout()
    m = re.search(rb"UIDNEXT (\d+)", b" ".join(d for d in (data or []) if isinstance(d, bytes)))
    return int(m.group(1)) if typ == "OK" and m else None


def _uidnext(im) -> int:
    """INBOX's `UIDNEXT` from the SELECT just made (0 when the server did not say)."""
    got = (getattr(im, "untagged_responses", None) or {}).get("UIDNEXT") or [b"0"]
    raw = got[-1].decode() if isinstance(got[-1], bytes) else str(got[-1])
    return int(raw) if raw.strip().isdigit() else 0


def _drop(im) -> None:
    """Close the connection (never reused: a timed-out read leaves the stream in doubt). Never raises."""
    try:
        im.shutdown()
    except (OSError, AttributeError) as e:
        logger.debug(f"Email: IDLE connection close: {e!r}")
