"""Archive / delete in the REAL mailbox (V2-543): folder discovery and the move out of INBOX. Mixed into `Mailbox`.

Before this, the connector's ONLY IMAP verbs were search/fetch/store+\\Seen — archiving or deleting a mail from the
widget had nowhere to go, so the operator had to open his real mailbox anyway. Folder discovery is RFC 6154
SPECIAL-USE first (Gmail/iCloud/Outlook all advertise it), common names second; Gmail's archive is its own case: it
advertises \\All (All Mail) and no \\Archive — there, expunging from INBOX IS archiving (label removal), the
documented default behavior of its IMAP bridge."""
import re

from loguru import logger

from .reads import _logout


class Unlocated(str):
    """A mail whose place in INBOX could not be read (the search failed, or nothing names it): the reason."""


def _header_id(im, uid):
    st, data = im.uid("FETCH", str(uid), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
    ids = [m for part in data or () if isinstance(part, tuple) for m in
           re.findall(rb"^Message-ID:\s*(<[^>]+>)[ \t]*\r?$", part[1], re.I | re.M)]
    return ids[0].decode("utf-8") if st == "OK" and len(ids) == 1 else ""


class _DisposeMixin:
    _FALLBACK_ARCHIVE = ("Archive", "Archivo")
    _FALLBACK_TRASH = ("Trash", "[Gmail]/Trash", "Deleted Messages", "Deleted Items", "Papelera")

    @staticmethod
    def _folders(im, *, delimiter: bool = False) -> list[tuple]:
        """LIST → [(attrs lowercase, folder name)], or [(attrs, name, hierarchy delimiter)] with `delimiter=True` —
        the delimiter is the server's own («/» on Gmail, «.» on many others; NIL when flat), and a reader that guesses
        it cuts «ana@example.com» down to «com». Best-effort parse; unparseable lines are skipped."""
        out: list[tuple] = []
        try:
            status, data = im.list()
            if status != "OK" or not data:
                return out
            for raw in data:
                line = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
                m = re.match(r'\(([^)]*)\)\s+("[^"]*"|NIL|nil)\s+"?(.+?)"?\s*$', line)
                if m:
                    sep = "" if m.group(2).upper() == "NIL" else m.group(2).strip('"').replace("\\\\", "\\")
                    out.append((m.group(1).lower(), m.group(3), sep) if delimiter else (m.group(1).lower(), m.group(3)))
        except Exception:
            pass
        return out

    def _dispose_uids(self, im, uids: list[str], folder: str | None) -> set[str]:
        """Return only confirmed UIDs in this selected INBOX. COPY alone leaves the original in place."""
        move = folder and any(c in ("MOVE", b"MOVE") for c in getattr(im, "capabilities", ()))
        quoted = f'"{folder}"' if folder else None
        confirmed = set()
        for uid in dict.fromkeys(uids):
            try:
                if folder and im.uid("MOVE" if move else "COPY", uid, quoted)[0] != "OK":
                    continue
                if move or im.uid("store", uid, "+FLAGS", "(\\Deleted)")[0] == "OK":
                    confirmed.add(uid)
            except Exception as exc:
                logger.warning(f"Email: disposal failed ({type(exc).__name__})")
        if confirmed and not move and im.expunge()[0] != "OK":
            return set()
        return confirmed

    def _destination(self, im, kind):
        """Gmail archives by removing the INBOX label. Other archives require a destination."""
        folders = self._folders(im)
        def special(flag):
            return next((name for attrs, name in folders if flag in attrs), None)
        if kind == "archive" and not special("\\archive") and special("\\all"):
            return None
        fallback = self._FALLBACK_ARCHIVE if kind == "archive" else self._FALLBACK_TRASH
        names = {name for _, name in folders}
        return special("\\" + kind) or next((n for n in fallback if n in names), "" if kind == "archive" else None)

    def dispose_each(self, keys, kind: str) -> list[tuple[bool, str]]:
        """One verdict per input, rechecking account and message in the session that performs the move."""
        from connectors.messaging.ingest import account_ref
        im = None
        try:
            if kind not in ("archive", "trash"):
                raise ValueError("invalid disposal")
            im = self._imap()
            dest = self._destination(im, kind)
            if dest == "":
                return [(False, "el buzón no tiene carpeta de archivo")] * len(keys)
            if im.select("INBOX")[0] != "OK":
                raise OSError("INBOX unavailable")
            account = account_ref("email", self.address)
            uids = [self._uid_in_inbox(im, k) if isinstance(k, dict) and account and k.get("accountId") == account
                    else Unlocated("account changed") for k in keys]
            found = [u for u in uids if u and not isinstance(u, Unlocated)]
            moved = self._dispose_uids(im, found, dest) if found else set()
            why = "no pude archivar" if kind == "archive" else "no pude borrar"
            return [(True, dest or kind) if u in moved else (False, why) for u in uids]
        except Exception as exc:
            return [(False, str(exc))] * len(keys)
        finally:
            _logout(im)

    @staticmethod
    def _uid_in_inbox(im, key: dict) -> str | None:
        """Resolve an exact RFC Message-ID in selected INBOX. None means absent, Unlocated means unsafe."""
        mid = str(key.get("messageId") or "")
        msgid = str(key.get("msgid") or (mid[4:] if mid.startswith("mid:") else "")).strip()
        # Without a stored UIDVALIDITY the same UID can name a different mail after a mailbox rebuild.
        if not re.fullmatch(r'<[^<>"\\\s]+>', msgid):
            return Unlocated("invalid Message-ID")
        try:
            st, data = im.uid("SEARCH", None, "HEADER", "Message-ID", f'"{msgid}"')
            if st != "OK" or not data or not isinstance(data[0], bytes):
                return Unlocated("INBOX search failed")
            got = data[0].decode("ascii").split()
            if not got:
                uid = mid.split(":", 1)[1] if mid.upper().startswith("INBOX:") else mid
                if uid.isascii() and uid.isdigit():
                    st, data = im.uid("SEARCH", None, f"UID {uid}")
                    if st != "OK" or not data or data[0] != b"":
                        return Unlocated("message identity changed")
                return None
            if len(got) != 1 or not got[0].isdigit():
                return Unlocated("ambiguous INBOX message")
            if _header_id(im, got[0]) != msgid:
                return Unlocated("message identity changed")
            return got[0]
        except Exception as exc:
            return Unlocated(f"INBOX lookup failed ({type(exc).__name__})")

    def locate(self, keys: list[dict]) -> list[str | None]:
        """For each key, the INBOX UID its mail has now, None (already out of the inbox) or `Unlocated` (unread: that part
        fails). One login. Raises on login."""
        im = self._imap()
        try:
            if im.select("INBOX")[0] != "OK":
                raise OSError("INBOX unavailable")
            return [self._uid_in_inbox(im, k) for k in keys]
        finally:
            _logout(im)

    def message_id_of(self, uid: str) -> str:
        """The RFC Message-ID of the INBOX mail `uid` — what a reply threads on when the order did not carry it. ''."""
        im = None
        try:
            im = self._imap()
            return _header_id(im, uid) if im.select("INBOX", readonly=True)[0] == "OK" else ""
        except Exception as e:  # noqa: BLE001 — unread: the reply leaves unthreaded, as before
            logger.debug(f"Email: Message-ID unread ({type(e).__name__})")
            return ""
        finally:
            _logout(im)

    def _dispose(self, keys, kind):
        results = self.dispose_each(keys, kind) if keys else []
        return next((r for r in results if not r[0]), results[0] if results else (True, "nada que hacer"))

    def archive(self, keys: list[dict]) -> tuple[bool, str]:
        """Archive verified messages. Success requires every move to succeed."""
        return self._dispose(keys, "archive")

    def trash(self, keys: list[dict]) -> tuple[bool, str]:
        """Trash verified messages. Success requires every move to succeed."""
        return self._dispose(keys, "trash")
