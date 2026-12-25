"""What widgets keep: rows by installation and collection, in one SQLite file. The host's own collections are rows too.

A commit is one transaction: the rows, what has to be delivered afterwards, and the mark that the call was done.
"""
from __future__ import annotations

import functools
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Callable

from widgets._host import blobs, outbox

_TABLES = """
CREATE TABLE IF NOT EXISTS row (seq INTEGER PRIMARY KEY AUTOINCREMENT, inst TEXT NOT NULL, coll TEXT NOT NULL, id TEXT NOT NULL,
  rev INTEGER NOT NULL, body TEXT NOT NULL, UNIQUE (inst, coll, id));
CREATE TABLE IF NOT EXISTS setting (inst TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (inst, name));
CREATE TABLE IF NOT EXISTS outgoing (seq INTEGER PRIMARY KEY AUTOINCREMENT, inst TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS undo (inst TEXT NOT NULL, call TEXT NOT NULL, act TEXT NOT NULL, rows TEXT NOT NULL, PRIMARY KEY (inst, call));
CREATE TABLE IF NOT EXISTS done (inst TEXT NOT NULL, call TEXT NOT NULL, answer TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (inst, call));
CREATE TABLE IF NOT EXISTS spoken (inst TEXT NOT NULL, at INTEGER NOT NULL);
"""
#: What takes a store that exists to the tables as they are written now, in order; its `user_version` says how many it has had. A table
#: that changes its shape adds its step here, in the same change. One that is already here is never edited.
STEPS = (
    "DROP TABLE IF EXISTS part;",                # nothing had written in it: `refused` came, and `again` stopped being unique
    # `mail`. The table as the step before left it, for a store that has none, and what is in it stays
    "CREATE TABLE IF NOT EXISTS part (id TEXT PRIMARY KEY, inst TEXT NOT NULL, ord TEXT NOT NULL, n INTEGER NOT NULL, act TEXT NOT NULL,"
    " op TEXT NOT NULL, of TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, mark TEXT NOT NULL,"
    " error TEXT NOT NULL, refused TEXT NOT NULL, looked INTEGER, again TEXT, at INTEGER NOT NULL, UNIQUE (inst, ord, n));"
    " ALTER TABLE part ADD COLUMN mail BLOB;",
    "ALTER TABLE part ADD COLUMN told TEXT NOT NULL DEFAULT ''; ALTER TABLE part ADD COLUMN looks INTEGER NOT NULL DEFAULT 0;",
)


def _alone(does):
    """One connection for every thread: whole, one at a time, so that nothing falls inside the transaction of another."""
    @functools.wraps(does)
    def held(self, *args, **kwargs):
        with self.lock:
            return does(self, *args, **kwargs)
    return held


class Store:
    """`mint` gives an id that was never given: the platform has one place for that, and it is not here."""

    def __init__(self, path: str, mint: Callable[[], str]):
        self.mint, self.lock = mint, threading.RLock()
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        [had] = self.db.execute("PRAGMA user_version").fetchone()
        self.db.executescript(f"BEGIN IMMEDIATE; {''.join(STEPS[had:])} {_TABLES + blobs.TABLE + outbox.TABLE}"
                              f" PRAGMA user_version={max(had, len(STEPS))}; COMMIT;")
        self.blobs = blobs.Blobs(self, Path(path).with_name("blobs"))
        self.outbox = outbox.Outbox(self)

    @_alone
    def rows(self, inst: str, coll: str) -> dict[str, dict]:
        """Every row by id, the oldest first."""
        got = self.db.execute("SELECT id, rev, body FROM row WHERE inst=? AND coll=? ORDER BY seq", (inst, coll))
        return {id: {**json.loads(body), "id": id, "rev": rev} for id, rev, body in got}

    @_alone
    def settings(self, inst: str) -> dict:
        return {n: json.loads(v) for n, v in self.db.execute("SELECT name, value FROM setting WHERE inst=?", (inst,))}

    @_alone
    def set(self, inst: str, name: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO setting VALUES (?, ?, ?)", (inst, name, json.dumps(value)))

    @_alone
    def answered(self, inst: str, call: str) -> dict | None:
        """What a call already done answered: an event or an order that arrives twice is done once."""
        got = self.db.execute("SELECT answer FROM done WHERE inst=? AND call=?", (inst, call)).fetchone()
        return json.loads(got[0]) if got else None

    @_alone
    def commit(self, inst: str, call: str, changes: dict, outgoing: list[tuple[str, dict]], answer: dict, act: str = "",
               also: Callable[[], None] = lambda: None) -> None:
        """`changes`: `(collection, id)` → the whole row, or None when it goes. `act`: an act of his, which he may undo. `also`: what else is
        written with it, or not at all."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            told = []
            for kind, body in outgoing:
                row = self.db.execute("INSERT INTO outgoing (inst, kind, body) VALUES (?, ?, ?)", (inst, kind, json.dumps(body, ensure_ascii=False)))
                if kind == "emit":
                    told.append([row.lastrowid, body])
                if kind == "say":
                    self.db.execute("INSERT INTO spoken VALUES (?, ?)", (inst, body["at"]))
            if act and (changes or told):
                before = [[coll, id, self._stored(inst, coll, id), row and row["rev"]] for (coll, id), row in changes.items()]
                self.db.execute("INSERT INTO undo VALUES (?, ?, ?, ?)", (inst, call, act, json.dumps([before, told], ensure_ascii=False)))
            for (coll, id), row in changes.items():
                self._write(inst, coll, id, row)
            self.db.execute("INSERT INTO done VALUES (?, ?, ?, ?)", (inst, call, json.dumps(answer, ensure_ascii=False), int(time.time())))
            also()
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def _stored(self, inst: str, coll: str, id: str) -> list | None:
        """`[seq, rev, body]` of a row as it is kept, or None."""
        got = self.db.execute("SELECT seq, rev, body FROM row WHERE inst=? AND coll=? AND id=?", (inst, coll, id)).fetchone()
        return got and list(got)

    def _write(self, inst: str, coll: str, id: str, row: dict | None) -> None:
        if row is None:
            self.db.execute("DELETE FROM row WHERE inst=? AND coll=? AND id=?", (inst, coll, id))
            return
        body = json.dumps({k: v for k, v in row.items() if k not in ("id", "rev")}, ensure_ascii=False)
        self.db.execute("INSERT INTO row (inst, coll, id, rev, body) VALUES (?, ?, ?, ?, ?) ON CONFLICT (inst, coll, id) "
                        "DO UPDATE SET rev=excluded.rev, body=excluded.body", (inst, coll, id, row["rev"], body))

    @_alone
    def undo(self, inst: str, call: str) -> tuple[str, list[dict]] | None:
        """Puts back every row that call changed, in its place, or none: only if each is still as that call left it. An event it
        emitted is taken off the queue, or told again to whoever heard it, marked `undone`.
        Answers the act and the rows, `{"collection", "id"}`; None when it cannot be undone (any more)."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            got = self.db.execute("SELECT act, rows FROM undo WHERE inst=? AND call=?", (inst, call)).fetchone()
            rows, told = json.loads(got[1]) if got else ([], [])
            now = [self._stored(inst, coll, id) for coll, id, _, _ in rows]
            whole = got is not None and all((n and n[1]) == left for n, (_, _, _, left) in zip(now, rows))
            for (coll, id, before, left) in rows if whole else ():
                self._write(inst, coll, id, None)
                if before:                      # a revision nobody has seen: who holds the old one learns it changed
                    self.db.execute("INSERT INTO row VALUES (?, ?, ?, ?, ?, ?)", (before[0], inst, coll, id, max(before[1], left or 0) + 1, before[2]))
            for number, body in told if whole else ():
                if not self.db.execute("DELETE FROM outgoing WHERE seq=?", (number,)).rowcount:
                    self.db.execute("INSERT INTO outgoing (inst, kind, body) VALUES (?, 'emit', ?)",
                                    (inst, json.dumps({**body, "undone": True}, ensure_ascii=False)))
            self.db.execute("DELETE FROM undo WHERE inst=? AND call=?", (inst, call) if whole else ("", ""))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return (got[0], [{"collection": coll, "id": id} for coll, id, _, _ in rows]) if whole else None

    @_alone
    def last(self, inst: str) -> tuple[str, list[str]]:
        """The act of the last order that may be undone, and its calls: an order that reached several rows is `<order>/<n>` for each."""
        got = self.db.execute("SELECT call, act FROM undo WHERE inst=? ORDER BY rowid DESC", (inst,)).fetchall()
        order = got[0][0].partition("/")[0] if got else ""
        return (got[0][1] if got else ""), [c for c, _ in got if c.partition("/")[0] == order]

    @_alone
    def waiting(self) -> list[tuple[int, str, str, dict]]:
        """What was committed and is still to be delivered: `(number, installation, kind, body)`, in order."""
        return [(n, i, k, json.loads(b)) for n, i, k, b in self.db.execute("SELECT seq, inst, kind, body FROM outgoing ORDER BY seq")]

    @_alone
    def delivered(self, number: int) -> None:
        self.db.execute("DELETE FROM outgoing WHERE seq=?", (number,))

    @_alone
    def spoken(self, inst: str, since: int) -> int:
        """How many sentences it has said since that instant."""
        self.db.execute("DELETE FROM spoken WHERE inst=? AND at<=?", (inst, since))
        return self.db.execute("SELECT COUNT(*) FROM spoken WHERE inst=?", (inst,)).fetchone()[0]

    @_alone
    def close(self) -> None:
        self.db.close()
