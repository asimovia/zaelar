"""The mail headers a widget sees (`connector:email.messages`), kept by the host, and what it is still to be told of them.

A row IS a place: account, folder, epoch of its numbers and number. The Message-ID never says which row a mail is: whoever sends
a mail writes it, and one that copied another's would take its row, its id and what hangs from it. A header holds words of a
stranger, cut and on one line. It is only a mirror: any of it can be asked again of the mailbox, so what is long unseen goes.
New tables, so no step of `steps.sql` makes them. They go with the widget (its data folder), a mailbox's rows go with that mailbox (`account`),
and a widget holds `MOST` rows at most.

`heard` is written in the transaction of the rows it speaks of, and leaves when the widget was told: a death in between tells it
later, never twice (its number is the identity of the call).
"""
from __future__ import annotations

import functools
import json

MOST = 1000                             # rows of one installation; past it, the longest unseen go
PAGE_S, FORGET_S = 7 * 86400, 30 * 86400    # a cursor is good for a week, and is known to be one of ours for a month
FIELDS = {"from": 320, "name": 120, "to": 200, "subject": 300}      # the words of others, and how many characters of each
MID = "_mid"                            # its Message-ID: to look for one that left where it was, never to say which row it is. No widget is given it
TABLE = """
CREATE TABLE IF NOT EXISTS mail (seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, inst TEXT NOT NULL, account TEXT NOT NULL,
  folder TEXT NOT NULL, validity INTEGER NOT NULL, uid INTEGER NOT NULL, rev INTEGER NOT NULL, body TEXT NOT NULL, looked INTEGER NOT NULL,
  checked INTEGER NOT NULL, UNIQUE (inst, account, folder, validity, uid));
CREATE TABLE IF NOT EXISTS mail_page (id TEXT PRIMARY KEY, inst TEXT NOT NULL, account TEXT NOT NULL, folder TEXT NOT NULL,
  validity INTEGER NOT NULL, before INTEGER NOT NULL, at INTEGER NOT NULL, UNIQUE (inst, account, folder, validity, before));
CREATE TABLE IF NOT EXISTS mail_at (inst TEXT PRIMARY KEY, account TEXT NOT NULL, connected INTEGER, validity INTEGER, uid INTEGER);
CREATE TABLE IF NOT EXISTS heard (seq INTEGER PRIMARY KEY AUTOINCREMENT, inst TEXT NOT NULL, event TEXT NOT NULL, facts TEXT NOT NULL);
"""


def one_line(text: object, most: int) -> str:
    """The words of a stranger as they go into a row: one line, nothing that is not seen, and not too long."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())[:most]


def _body(row: dict) -> str:
    return json.dumps({**{k: one_line(row.get("fromName" if k == "name" else k), most) for k, most in FIELDS.items()}, "at": int(row.get("ts") or 0),
                       "unread": not row.get("seen"), "answered": bool(row.get("answered")), MID: str(row.get("mid") or "")}, ensure_ascii=False)


def _whole(does):
    """One transaction, alone."""
    @functools.wraps(does)
    def held(self, *args, **kwargs):
        with self.store.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                got = does(self, *args, **kwargs)
                self.db.execute("COMMIT")
                return got
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
    return held


class Letters:
    def __init__(self, store):
        self.store, self.db = store, store.db

    # ── what is read ─────────────────────────────────────────────────────────────────────────────────────────────

    def rows(self, inst: str, account: str, ids: list[str] | None = None, latest: int = 0) -> dict[str, dict]:
        """The rows of that account by id, the oldest first; those, in the order given; or the `latest` ones seen, the last first."""
        order = "looked DESC, seq DESC" if latest else "seq"
        with self.store.lock:
            got = self.db.execute(f"SELECT id, rev, folder, checked, body FROM mail WHERE inst=? AND account=? ORDER BY {order} LIMIT ?",
                                  (inst, account, latest or -1)).fetchall()
        rows = {id: {**{k: v for k, v in json.loads(body).items() if k != MID}, "id": id, "rev": rev, "ref": id, "folder": folder, "checked": checked} for id, rev, folder, checked, body in got}
        return rows if ids is None else {i: rows[i] for i in ids if i in rows}

    def place(self, inst: str, account: str, id: str) -> tuple[str, int, int] | None:
        """`(folder, validity, uid)` of a row of that account."""
        with self.store.lock:
            return self.db.execute("SELECT folder, validity, uid FROM mail WHERE inst=? AND account=? AND id=?", (inst, account, id)).fetchone()

    def seen_since(self, inst: str, account: str, when: int) -> dict[str, dict[int, tuple[str, int, dict]]]:
        """Folder → UID → `(id, validity, body)` of the rows seen since then, the last ones first."""
        out: dict = {}
        with self.store.lock:
            for folder, uid, id, validity, body in self.db.execute(
                    "SELECT folder, uid, id, validity, body FROM mail WHERE inst=? AND account=? AND looked>=? ORDER BY looked DESC, seq DESC", (inst, account, when)):
                out.setdefault(folder, {}).setdefault(uid, (id, validity, json.loads(body)))
        return out

    # ── what the mailbox said ────────────────────────────────────────────────────────────────────────────────────

    def _keep(self, inst: str, account: str, folder: str, validity: int, rows: list[dict], now: int) -> list[str]:
        """The headers as the mailbox gave them; the id of each. One that says the same keeps its revision. A folder that was numbered
        again holds none of the rows it had."""
        old = (inst, account, folder, validity)
        if gone := [id for id, in self.db.execute("SELECT id FROM mail WHERE inst=? AND account=? AND folder=? AND validity!=?", old)]:
            self.db.execute("DELETE FROM mail WHERE inst=? AND account=? AND folder=? AND validity!=?", old)
            self._tell(inst, "changed", {"ids": [], "gone": gone})
        ids = []
        for row in rows:
            at, body = (inst, account, folder, validity, int(row["uid"])), _body(row)
            had = self.db.execute("SELECT id, rev, body FROM mail WHERE inst=? AND account=? AND folder=? AND validity=? AND uid=?", at).fetchone()
            if had:
                self.db.execute("UPDATE mail SET rev=?, body=?, looked=?, checked=? WHERE id=?", (had[1] + (had[2] != body), body, now, now, had[0]))
            else:
                self.db.execute("INSERT INTO mail (inst, account, folder, validity, uid, id, rev, body, looked, checked) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)",
                                (*at, id := self.store.mint(), body, now, now))
            ids.append(had[0] if had else id)
        self.db.execute("DELETE FROM mail WHERE inst=? AND seq NOT IN (SELECT seq FROM mail WHERE inst=? ORDER BY looked DESC, seq DESC LIMIT ?)", (inst, inst, MOST))
        return ids

    @_whole
    def keep(self, inst: str, account: str, folder: str, validity: int, rows: list[dict], now: int) -> list[str]:
        return self._keep(inst, account, folder, validity, rows, now)

    @_whole
    def look(self, id: str, now: int) -> None:
        self.db.execute("UPDATE mail SET looked=? WHERE id=?", (now, id))

    def at(self, inst: str) -> dict:
        """Where the INBOX was left, and whose it is."""
        with self.store.lock:
            got = self.db.execute("SELECT account, connected, validity, uid FROM mail_at WHERE inst=?", (inst,)).fetchone()
        return dict(zip(("account", "connected", "validity", "uid"), got or ("", None, None, 0)))

    @_whole
    def came(self, inst: str, account: str, got: dict, now: int) -> None:
        """What arrived after where it was left, all of it as one event: fifty letters are one call of the widget."""
        ids = self._keep(inst, account, "INBOX", got["validity"], got["rows"], now)
        if ids:
            self._tell(inst, "arrived", {"ids": ids, "n": got["n"]})
        self.db.execute("INSERT INTO mail_at VALUES (?, ?, NULL, ?, ?) ON CONFLICT (inst) DO UPDATE SET validity=excluded.validity, uid=excluded.uid",
                        (inst, account, got["validity"], got["uid"]))

    @_whole
    def changed(self, inst: str, asked: list[tuple[str, dict | None, tuple, list | None]], now: int) -> None:
        """`(id, its flags, the place asked about, where it is)` of each row asked about. Its flags are None when that folder no longer holds
        it: it goes, or follows its mail to where it is. One that was moved while it was asked is in another place, and nothing is said of it."""
        ids, gone = [], []
        for id, flags, was, there in asked:
            had = self.db.execute("SELECT body FROM mail WHERE id=? AND inst=? AND (folder, validity, uid)=(?, ?, ?)", (id, inst, *was)).fetchone()
            if not had:
                continue
            if flags is None and there:
                self._put(id, inst, there, now)
                ids.append(id)
                continue
            if flags is None:
                self.db.execute("DELETE FROM mail WHERE id=?", (id,))
                gone.append(id)
                continue
            other = (body := json.loads(had[0])) != (new := {**body, **flags})
            self.db.execute("UPDATE mail SET body=?, rev=rev+?, checked=? WHERE id=?", (json.dumps(new, ensure_ascii=False), other, now, id))
            ids += [id] * other
        if ids or gone:
            self._tell(inst, "changed", {"ids": ids, "gone": gone})

    def _put(self, id: str, inst: str, at: list, now: int) -> None:
        """The row is now of that place. One the mailbox had shown there meanwhile is the same mail: his keeps its id."""
        self.db.execute("DELETE FROM mail WHERE inst=? AND account=(SELECT account FROM mail WHERE id=?) AND (folder, validity, uid)=(?, ?, ?) AND id!=?",
                        (inst, id, *at, id))
        self.db.execute("UPDATE mail SET folder=?, validity=?, uid=?, rev=rev+1, checked=? WHERE id=? AND inst=?", (*at, now, id, inst))

    @_whole
    def moved(self, inst: str, those: list[tuple[str, list | None, bool | None]], now: int) -> None:
        """What an order of his did: `(id, where it is now, unread)` of each. With no place it left and nobody knows to where: its row goes."""
        ids, gone = [], []
        for id, at, unread in those:
            got = self.db.execute("SELECT body FROM mail WHERE id=? AND inst=?", (id, inst)).fetchone()
            if not got:
                continue
            if at is None:
                self.db.execute("DELETE FROM mail WHERE id=?", (id,))
                gone.append(id)
                continue
            self._put(id, inst, at, now)
            if unread is not None:
                self.db.execute("UPDATE mail SET body=? WHERE id=?", (json.dumps({**json.loads(got[0]), "unread": unread}, ensure_ascii=False), id))
            ids.append(id)
        if ids or gone:
            self._tell(inst, "changed", {"ids": ids, "gone": gone})

    @_whole
    def account(self, inst: str, account: str, connected: bool) -> bool:
        """Whose mailbox it is now. Of another one nothing stays: neither a row, nor a page to go on from, nor what was still to be told."""
        was = self.db.execute("SELECT account, connected FROM mail_at WHERE inst=?", (inst,)).fetchone()
        if was and was[0] == account and was[1] == connected:
            return False
        if was and was[0] != account:
            self.db.execute("DELETE FROM mail_at WHERE inst=?", (inst,))
            self.db.execute("DELETE FROM heard WHERE inst=?", (inst,))
        for table in ("mail", "mail_page"):
            self.db.execute(f"DELETE FROM {table} WHERE inst=? AND account!=?", (inst, account))
        self.db.execute("INSERT INTO mail_at VALUES (?, ?, ?, NULL, 0) ON CONFLICT (inst) DO UPDATE SET connected=excluded.connected", (inst, account, connected))
        self._tell(inst, "account", {"connected": connected})
        return True

    # ── pages ────────────────────────────────────────────────────────────────────────────────────────────────────

    @_whole
    def cursor(self, inst: str, account: str, folder: str, validity: int, before: int, now: int) -> str:
        """The next page, by a name that says nothing. The same page has the same one."""
        self.db.execute("DELETE FROM mail_page WHERE inst=? AND at<?", (inst, now - FORGET_S))
        self.db.execute("INSERT INTO mail_page VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (inst, account, folder, validity, before) DO UPDATE SET at=excluded.at",
                        (self.store.mint(), inst, account, folder, validity, before, now))
        return self.db.execute("SELECT id FROM mail_page WHERE inst=? AND account=? AND folder=? AND validity=? AND before=?",
                               (inst, account, folder, validity, before)).fetchone()[0]

    def page(self, inst: str, id: str) -> dict | None:
        """What a cursor stands for; None when it is not one of ours."""
        with self.store.lock:
            got = self.db.execute("SELECT account, folder, validity, before, at FROM mail_page WHERE inst=? AND id=?", (inst, id)).fetchone()
        return got and dict(zip(("account", "folder", "validity", "before", "at"), got))

    # ── what it is still to be told ──────────────────────────────────────────────────────────────────────────────

    def _tell(self, inst: str, event: str, facts: dict) -> None:
        self.db.execute("INSERT INTO heard (inst, event, facts) VALUES (?, ?, ?)", (inst, event, json.dumps(facts)))

    def heard(self, inst: str) -> list[tuple[int, str, dict]]:
        with self.store.lock:
            return [(n, e, json.loads(f)) for n, e, f in self.db.execute("SELECT seq, event, facts FROM heard WHERE inst=? ORDER BY seq", (inst,))]

    @_whole
    def told(self, number: int) -> None:
        self.db.execute("DELETE FROM heard WHERE seq=?", (number,))
