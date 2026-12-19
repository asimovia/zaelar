"""The INBOX reads (read/unread, new, scrollback, activity). Every body is fetched with BODY.PEEK[] so reading never
sets \\Seen, and no read raises upward. Mixed into `Mailbox`."""
import contextlib
import datetime as _dt
import logging
import re

from .parse import parse_message

_log = logging.getLogger("zaelar.email")


def _logout(im) -> None:
    if im is None:
        return
    try:
        im.logout()
    except Exception as e:  # noqa: BLE001 — the read is done; a failed logout only leaves the server to time it out
        _log.debug(f"Email: IMAP logout failed: {e!r}")


def _uid_list(im, *criteria) -> list[str]:
    """`UID SEARCH <criteria>` → UIDs as strings in the server's order; [] on a non-OK or empty answer."""
    status, data = im.uid("search", None, *criteria)
    if status != "OK" or not data or not data[0]:
        return []
    return [u.decode() if isinstance(u, bytes) else str(u) for u in data[0].split()]


def _fetch_parsed(im, uid: str, media_dir: str | None) -> dict | None:
    """One UID, fetched with BODY.PEEK and parsed; None when the server has nothing or the parse fails."""
    status, data = im.uid("fetch", uid, "(BODY.PEEK[])")
    if status != "OK" or not data or not data[0]:
        return None
    try:
        return parse_message(uid, data[0][1], media_dir=media_dir)
    except Exception:
        return None


def _collect(im, uids, media_dir: str | None, into: list, own="") -> list:
    """Fetch and parse `uids` in order, appending to `into` as it goes (a failure keeps what was already read)."""
    for uid in uids:
        parsed = _fetch_parsed(im, str(uid), media_dir)
        if parsed is not None:
            from connectors.messaging import ingest
            parsed["accountId"] = ingest.account_ref("email", own)
            into.append(parsed)
    return into


class _ReadsMixin:
    @contextlib.contextmanager
    def _inbox(self):
        """An IMAP connection with INBOX selected, logged out on the way out (a no-op on a poll's shared one)."""
        im = self._imap()
        try:
            im.select("INBOX")
            yield im
        finally:
            _logout(im)

    def inbox_split(self) -> tuple[set[str], list[str]]:
        """`(UIDs already READ, UIDs UNREAD oldest-first)` — what the connector's `seen` set is seeded with, and what
        it must still show (V2-606). Seeding `seen` with the whole INBOX hid every unread mail on connect; the line
        drawn here is the operator's own: what he has read is dealt with, what he has not is what he wants to see.

        Fail-soft: any failure, or a server that answers neither search, returns `(everything, [])` — a connector
        that cannot tell read from unread must not dump a whole mailbox into the widget."""
        try:
            with self._inbox() as im:
                read, unread = set(_uid_list(im, "SEEN")), _uid_list(im, "UNSEEN")
        except Exception:
            return self.all_uids(), []
        if not read and not unread:
            return self.all_uids(), []
        return read, unread

    def inbox_validity(self) -> int | None:
        """INBOX's `UIDVALIDITY` (the epoch its UIDs are numbered in), or None when the server did not say — then no
        cursor applies and the connector seeds as on a first connect."""
        answer, im = "", None
        try:
            im = self._imap()
            status, data = im.status("INBOX", "(UIDVALIDITY)")
            if status == "OK" and data and data[0]:
                answer = data[0].decode() if isinstance(data[0], bytes) else str(data[0])
        except Exception as e:  # noqa: BLE001
            _log.info(f"Email: INBOX UIDVALIDITY unreadable ({type(e).__name__}) — no cursor this connect")
        finally:
            _logout(im)
        found = re.search(r"UIDVALIDITY\s+(\d+)", answer, re.I)
        epoch = int(found.group(1)) if found else 0
        return epoch or None

    def all_uids(self) -> set[str]:
        """Every current INBOX UID ({} on failure). The fail-soft floor of `inbox_split`."""
        try:
            with self._inbox() as im:
                return set(_uid_list(im, "ALL"))
        except Exception:
            return set()

    def fetch_new(self, seen: set[str], media_dir: str | None = None) -> list[dict]:
        """INBOX mail whose UID is not in `seen`, parsed (BODY.PEEK: nothing is marked read). `seen` is NOT
        mutated — the caller adds to it after publishing. `media_dir` (V2-543): where attachments go; None reads
        text only."""
        out: list[dict] = []
        try:
            with self._inbox() as im:
                _collect(im, (u for u in _uid_list(im, "ALL") if u not in seen), media_dir, out, self.address)
        except Exception:
            pass
        return out

    def fetch_older(self, address: str, before_uid: str, limit: int = 30,
                    media_dir: str | None = None) -> tuple[list[dict], bool]:
        """Mail from `address` with a UID below `before_uid` («load previous»). Returns (messages, reached_start).
        UIDs only grow within a mailbox, so «older» is a number comparison; BODY.PEEK keeps it unread."""
        try:
            cutoff = int(str(before_uid))
        except (TypeError, ValueError):
            return [], False
        out: list[dict] = []
        try:
            with self._inbox() as im:
                sender = (address or "").replace('"', "")
                from_them = _uid_list(im, "FROM", f'"{sender}"')
                if not from_them:
                    return out, True             # nothing from them at all: no earlier mail to offer
                older = sorted(n for n in map(int, from_them) if n < cutoff)
                _collect(im, older[-limit:], media_dir, out, self.address)
                return out, len(older) <= limit
        except Exception:
            return out, False

    def search_since(self, hours: float, limit: int = 100,
                     media_dir: str | None = None) -> list[dict]:
        """INBOX mail from the last `hours`, the newest `limit`, parsed (V2-624 — the platform-wide activity pull).
        IMAP SINCE has DAY granularity, so this returns everything from the cutoff's day on and the SERVICE trims
        by each message's own timestamp. BODY.PEEK: pulling activity marks nothing read."""
        out: list[dict] = []
        try:
            day = (_dt.datetime.now() - _dt.timedelta(hours=float(hours))).strftime("%d-%b-%Y")
            with self._inbox() as im:
                recent = sorted(map(int, _uid_list(im, "SINCE", day)))
                _collect(im, recent[-max(1, int(limit)):], media_dir, out, self.address)
        except Exception:
            pass
        return out
