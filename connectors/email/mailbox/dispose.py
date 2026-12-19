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

    def _dispose_uids(self, im, uids: list[str], folder: str | None) -> bool:
        """Move `uids` out of INBOX: to `folder` when given (UID MOVE where advertised, else COPY+\\Deleted),
        plain \\Deleted otherwise; one EXPUNGE at the end. INBOX must already be selected."""
        moved_any = False
        caps = tuple((c if isinstance(c, str) else c.decode("ascii", "ignore")).upper()
                     for c in (getattr(im, "capabilities", None) or ()))
        can_move = "MOVE" in caps
        quoted = f'"{folder}"' if folder else None
        for uid in uids:
            try:
                if folder and can_move:
                    st, _ = im.uid("MOVE", uid, quoted)
                    moved_any = moved_any or st == "OK"
                    continue
                if folder:
                    st, _ = im.uid("COPY", uid, quoted)
                    if st != "OK":
                        continue
                im.uid("store", uid, "+FLAGS", "(\\Deleted)")
                moved_any = True
            except Exception:
                continue
        try:
            im.expunge()
        except Exception:
            pass
        return moved_any

    def _dispose(self, uids: list[str | dict], kind: str) -> tuple[bool, str]:
        uids = [u for u in (uids or []) if u]
        if not uids:
            return True, "nada que hacer"
        im = None
        try:
            im = self._imap()
            folders = self._folders(im)
            by_attr = {name for attrs, name in folders}
            def attr_folder(flag: str) -> str | None:
                return next((name for attrs, name in folders if flag in attrs), None)
            if im.select("INBOX")[0] != "OK":
                return False, "INBOX unavailable"
            if isinstance(uids[0], dict):
                from connectors.messaging.ingest import account_ref
                account = account_ref("email", self.address)
                uids = [self._uid_in_inbox(im, k) if account and k.get("accountId") == account else None for k in uids]
                if any(not u or isinstance(u, Unlocated) for u in uids):
                    return False, "message identity changed"
            if kind == "archive":
                dest = attr_folder("\\archive")
                if dest is None and attr_folder("\\all") is not None:
                    # Gmail: no \Archive folder exists; expunging from INBOX removes the label and the mail
                    # stays in All Mail — that IS its archive.
                    ok = self._dispose_uids(im, uids, None)
                    return ok, ("archivado (fuera de Recibidos)" if ok else "no pude archivar")
                if dest is None:
                    dest = next((n for n in self._FALLBACK_ARCHIVE if n in by_attr), None)
                if dest is None:
                    return False, "el buzón no tiene carpeta de archivo"
                ok = self._dispose_uids(im, uids, dest)
                return ok, (f"archivado en {dest}" if ok else "no pude archivar")
            # trash
            dest = attr_folder("\\trash") or next((n for n in self._FALLBACK_TRASH if n in by_attr), None)
            ok = self._dispose_uids(im, uids, dest)   # dest None → plain \Deleted+EXPUNGE (true delete)
            return ok, ((f"movido a {dest}" if dest else "borrado del buzón") if ok else "no pude borrar")
        except Exception as e:
            return False, str(e)
        finally:
            _logout(im)

    @staticmethod
    def _uid_in_inbox(im, key: dict) -> str | None:
        """The INBOX UID of the mail `key` names (V2-965): its stored UID while that mail is still there, else the one its
        RFC Message-ID has now (`UID SEARCH HEADER Message-ID`) — a mail found in the archive, or listed before the
        inbox moved. None ONLY when a search that worked found it nowhere (it is already out of INBOX); a search that
        failed, or a key with neither id, is `Unlocated` — that part of the order fails, it is never taken as done.
        INBOX must already be selected."""
        mid = str(key.get("messageId") or "")
        msgid = str(key.get("msgid") or (mid[4:] if mid.startswith("mid:") else "")).strip()
        uid = mid if mid.isdigit() else (mid.rpartition(":")[2] if mid.upper().startswith("INBOX:") else "")
        try:
            if msgid:
                if not re.fullmatch(r'<[^<>"\\\s]+>', msgid):
                    return Unlocated("invalid Message-ID")
                criterion = ("HEADER", "Message-ID", f'"{msgid}"')
            elif uid.isascii() and uid.isdigit():
                criterion = (f"UID {uid}",)
            else:
                return Unlocated("invalid UID")
            st, data = im.uid("SEARCH", None, *criterion)
            if st != "OK" or not data or not isinstance(data[0], bytes):
                return Unlocated("INBOX search failed")
            got = data[0].decode("ascii").split()
            if not got:
                if msgid and uid and _DisposeMixin._uid_in_inbox(im, {"messageId": uid}) is not None:
                    return Unlocated("message identity changed")
                return None
            if len(got) != 1 or not got[0].isdigit():
                return Unlocated("ambiguous INBOX message")
            if (_header_id(im, got[0]) != msgid if msgid else got[0] != uid):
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

    def archive(self, uids: list[str | dict]) -> tuple[bool, str]:
        """Archive the given INBOX UIDs in the REAL mailbox. Returns (ok, human reason)."""
        return self._dispose(uids, "archive")

    def trash(self, uids: list[str | dict]) -> tuple[bool, str]:
        """Delete the given INBOX UIDs in the REAL mailbox (to Trash where one exists). Returns (ok, reason)."""
        return self._dispose(uids, "trash")
