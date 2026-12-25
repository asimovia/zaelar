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


#: why a mail was not taken out of INBOX, each with a line he hears (`service/orders`): nothing was touched in the first two
CANNOT_MOVE, NO_BIN, LEFT_MARKED = "mail_cannot_move", "mail_no_bin", "mail_left_marked"


def _can(im) -> set[str]:
    """What the server says it knows, asked now: many say less before the login, which is what `im.capabilities` holds."""
    try:
        st, data = im.capability()
        if st == "OK" and data and data[0]:
            return set(data[0].decode("ascii", "replace").upper().split())
    except Exception:  # noqa: BLE001 — what it said before the login stands
        pass
    return {(c.decode() if isinstance(c, bytes) else str(c)).upper() for c in getattr(im, "capabilities", ())}


def _msgid(key: dict) -> str:
    mid = str(key.get("messageId") or "")
    return str(key.get("msgid") or (mid[4:] if mid.startswith("mid:") else "")).strip()


def _header_id(im, uid):
    st, data = im.uid("FETCH", str(uid), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
    ids = [m for part in data or () if isinstance(part, tuple) for m in
           re.findall(rb"^Message-ID:\s*(<[^>]+>)[ \t]*\r?$", part[1], re.I | re.M)]
    return ids[0].decode("utf-8") if st == "OK" and len(ids) == 1 else ""


def _found(im, msgid: str) -> list[str]:
    """The UIDs, in the selected folder, of the mails whose Message-ID is exactly that one. Raises when it cannot be read."""
    if not re.fullmatch(r'<[^<>"\\\s]+>', msgid):
        raise ValueError("invalid Message-ID")
    st, data = im.uid("SEARCH", None, "HEADER", "Message-ID", f'"{msgid}"')
    if st != "OK" or not data or not isinstance(data[0], bytes):
        raise OSError("the search failed")
    return [uid for uid in data[0].decode("ascii").split() if _header_id(im, uid) == msgid]


class _DisposeMixin:
    _FALLBACK_ARCHIVE = ("Archive", "Archivo")
    _FALLBACK_TRASH = ("Trash", "[Gmail]/Trash", "Deleted Messages", "Deleted Items", "Papelera")
    _FALLBACK_SENT = ("Sent", "[Gmail]/Sent Mail", "Sent Messages", "Sent Items", "Enviados")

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

    def _dispose_uids(self, im, uids: dict[str, str], folder: str | None) -> dict[str, str]:
        """Takes those mails (UID → Message-ID) out of this selected INBOX, one by one, and answers why not for each that stayed ('' when
        nobody knows). Without MOVE it is marked and only IT is expunged: a plain EXPUNGE would delete for good whatever another client had
        marked there. So with neither MOVE nor UIDPLUS nothing is copied nor marked."""
        can = _can(im)
        move = bool(folder) and "MOVE" in can
        if not move and "UIDPLUS" not in can:
            return dict.fromkeys(uids, CANNOT_MOVE)
        stayed = {}
        for uid, msgid in uids.items():
            marked = False
            try:
                if folder and im.uid("MOVE" if move else "COPY", uid, f'"{folder}"')[0] != "OK":
                    stayed[uid] = ""
                    continue
                if move:
                    continue
                marked = True                           # it may be, also when the answer does not come
                if im.uid("STORE", uid, "+FLAGS", "(\\Deleted)")[0] == "OK" and im.uid("EXPUNGE", uid)[0] == "OK":
                    continue
            except Exception as exc:
                logger.warning(f"Email: disposal failed ({type(exc).__name__})")
            became = self._unmark(im, uid, msgid) if marked else ""
            if became is not None:                      # else it had gone, and only the answer was lost
                stayed[uid] = became
        return stayed

    def _unmark(self, im, uid: str, msgid: str, folder: str = "INBOX") -> str | None:
        """Takes back the mark of a mail that was not expunged: left on, the next EXPUNGE of any other client deletes it. By a new login
        when that connection is dead. '' done, LEFT_MARKED it could not be, None the mail is not there any more."""
        try:
            if im.uid("STORE", uid, "-FLAGS", "(\\Deleted)")[0] == "OK":
                return ""
        except Exception:  # noqa: BLE001 — by another one
            pass
        other = None
        try:
            other = self._login()
            if other.select(f'"{folder}"')[0] != "OK":
                return LEFT_MARKED
            there = _found(other, msgid)
            if uid not in there:
                return LEFT_MARKED if there else None   # another number: nothing here says which one bears the mark
            return "" if other.uid("STORE", uid, "-FLAGS", "(\\Deleted)")[0] == "OK" else LEFT_MARKED
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Email: a mail that stayed could not be unmarked ({type(exc).__name__})")
            return LEFT_MARKED
        finally:
            _logout(other)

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
            if kind == "trash" and not dest:            # he was asked about a bin: with none, it would be gone for good
                return [(False, NO_BIN)] * len(keys)
            if im.select("INBOX")[0] != "OK":
                raise OSError("INBOX unavailable")
            account = account_ref("email", self.address)
            uids = [self._uid_in_inbox(im, k) if isinstance(k, dict) and account and k.get("accountId") == account
                    else Unlocated("account changed") for k in keys]
            found = [u for u in uids if u and not isinstance(u, Unlocated)]
            stayed = self._dispose_uids(im, {u: _msgid(k) for u, k in zip(uids, keys) if u in found}, dest)
            why = "no pude archivar" if kind == "archive" else "no pude borrar"
            return [(True, dest or kind) if u in found and u not in stayed else (False, stayed.get(u) or why) for u in uids]
        except Exception as exc:
            return [(False, str(exc))] * len(keys)
        finally:
            _logout(im)

    @staticmethod
    def _uid_in_inbox(im, key: dict) -> str | None:
        """Resolve an exact RFC Message-ID in selected INBOX. None means absent, Unlocated means unsafe."""
        mid, msgid = str(key.get("messageId") or ""), _msgid(key)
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

    def _folder_for(self, im, kind: str) -> str:
        """The mailbox's own bin or Sent folder, as it declares it, else by its usual name; '' when it has none."""
        folders = self._folders(im)
        names = {name for _, name in folders}
        usual = self._FALLBACK_SENT if kind == "sent" else self._FALLBACK_TRASH
        return next((name for attrs, name in folders if "\\" + kind in attrs), None) or next((n for n in usual if n in names), "")

    def was_sent(self, msgid: str) -> bool | None:
        """Is that mail in the Sent folder? None when it could not be looked for. False proves nothing: not every provider
        keeps a copy there of what leaves by SMTP."""
        im = None
        try:
            im = self._imap()
            folder = self._folder_for(im, "sent")
            if not folder or im.select(f'"{folder}"', readonly=True)[0] != "OK":
                return None
            return bool(_found(im, msgid))
        except Exception as e:  # noqa: BLE001 — not read is not «it is not there»
            logger.warning(f"Email: the Sent folder could not be read ({type(e).__name__})")
            return None
        finally:
            _logout(im)

    def can_come_back(self, keys: list[dict]) -> list[bool]:
        """Before anything is moved: which of these mails `restore` could bring back from the bin. That takes a bin and
        two things checked here: INBOX has one mail with its Message-ID, not two (`_uid_in_inbox`), and the bin has none, since `restore`
        finds it there by that alone. What could not be read is a no: whoever asks then asks him."""
        im = None
        try:
            im = self._imap()
            folder = self._folder_for(im, "trash")
            if not folder or im.select("INBOX", readonly=True)[0] != "OK":
                return [False] * len(keys)
            here = [self._uid_in_inbox(im, k) for k in keys]
            ids = [_header_id(im, u) if u and not isinstance(u, Unlocated) else "" for u in here]
            if im.select(f'"{folder}"', readonly=True)[0] != "OK":
                return [False] * len(keys)
            return [bool(i) and not _found(im, i) for i in ids]
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Email: whether a mail can come back could not be read ({type(e).__name__})")
            return [False] * len(keys)
        finally:
            _logout(im)

    def restore(self, msgid: str) -> tuple[bool, str]:
        """The way back of `trash`: that mail, from the bin to INBOX. Returns (True, the UID it has there now) or (False, why not).
        It is never the UID it had; '' when it came back and its new one could not be read.

        Nothing else in the bin is touched: a plain EXPUNGE would delete for good whatever another client had marked there,
        so with neither MOVE nor UIDPLUS the bin keeps its copy."""
        im = None
        try:
            im = self._imap()
            folder = self._folder_for(im, "trash")
            if not folder:
                return False, "no bin"
            if im.select(f'"{folder}"')[0] != "OK":
                return False, "the bin could not be opened"
            uids = _found(im, msgid)
            if len(uids) != 1:
                return False, "several in the bin" if uids else "not in the bin"
            can = _can(im)
            if im.uid("MOVE" if "MOVE" in can else "COPY", uids[0], '"INBOX"')[0] != "OK":
                return False, "the mailbox refused it"
            if "MOVE" not in can and "UIDPLUS" in can and im.uid("STORE", uids[0], "+FLAGS", "(\\Deleted)")[0] == "OK":
                im.uid("EXPUNGE", uids[0])
            return True, self._now_in_inbox(im, msgid)
        except Exception as e:  # noqa: BLE001
            return False, str(e) or type(e).__name__
        finally:
            _logout(im)

    @staticmethod
    def _now_in_inbox(im, msgid: str) -> str:
        try:
            uids = _found(im, msgid) if im.select("INBOX", readonly=True)[0] == "OK" else []
        except Exception:  # noqa: BLE001 — it came back all the same
            uids = []
        return uids[0] if len(uids) == 1 else ""

    def _dispose(self, keys, kind):
        results = self.dispose_each(keys, kind) if keys else []
        return next((r for r in results if not r[0]), results[0] if results else (True, "nada que hacer"))

    def archive(self, keys: list[dict]) -> tuple[bool, str]:
        """Archive verified messages. Success requires every move to succeed."""
        return self._dispose(keys, "archive")

    def trash(self, keys: list[dict]) -> tuple[bool, str]:
        """Trash verified messages. Success requires every move to succeed."""
        return self._dispose(keys, "trash")
