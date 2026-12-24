"""What widgets keep: rows by installation and collection, in one SQLite file. The host's own collections are rows too.

A commit is one transaction: the rows, what has to be delivered afterwards, and the mark that the call was done.
"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Callable

_TABLES = """
CREATE TABLE IF NOT EXISTS row (seq INTEGER PRIMARY KEY AUTOINCREMENT, inst TEXT NOT NULL, coll TEXT NOT NULL, id TEXT NOT NULL,
  rev INTEGER NOT NULL, body TEXT NOT NULL, UNIQUE (inst, coll, id));
CREATE TABLE IF NOT EXISTS setting (inst TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (inst, name));
CREATE TABLE IF NOT EXISTS outgoing (seq INTEGER PRIMARY KEY AUTOINCREMENT, inst TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS undo (inst TEXT NOT NULL, call TEXT NOT NULL, act TEXT NOT NULL, rows TEXT NOT NULL, PRIMARY KEY (inst, call));
CREATE TABLE IF NOT EXISTS done (inst TEXT NOT NULL, call TEXT NOT NULL, answer TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (inst, call));
"""


class Store:
    """`mint` gives an id that was never given: the platform has one place for that, and it is not here."""

    def __init__(self, path: str, mint: Callable[[], str]):
        self.mint = mint
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_TABLES)

    def rows(self, inst: str, coll: str) -> dict[str, dict]:
        """Every row by id, the oldest first."""
        got = self.db.execute("SELECT id, rev, body FROM row WHERE inst=? AND coll=? ORDER BY seq", (inst, coll))
        return {id: {**json.loads(body), "id": id, "rev": rev} for id, rev, body in got}

    def settings(self, inst: str) -> dict:
        return {n: json.loads(v) for n, v in self.db.execute("SELECT name, value FROM setting WHERE inst=?", (inst,))}

    def set(self, inst: str, name: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO setting VALUES (?, ?, ?)", (inst, name, json.dumps(value)))

    def answered(self, inst: str, call: str) -> dict | None:
        """What a call already done answered: an event or an order that arrives twice is done once."""
        got = self.db.execute("SELECT answer FROM done WHERE inst=? AND call=?", (inst, call)).fetchone()
        return json.loads(got[0]) if got else None

    def commit(self, inst: str, call: str, changes: dict, outgoing: list[tuple[str, dict]], answer: dict, act: str = "") -> None:
        """`changes`: `(collection, id)` → the whole row, or None when it goes. `act`: an act of his, which he may undo."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if act and changes:
                before = [[coll, id, self._stored(inst, coll, id), row and row["rev"]] for (coll, id), row in changes.items()]
                self.db.execute("INSERT INTO undo VALUES (?, ?, ?, ?)", (inst, call, act, json.dumps(before, ensure_ascii=False)))
            for (coll, id), row in changes.items():
                self._write(inst, coll, id, row)
            self.db.executemany("INSERT INTO outgoing (inst, kind, body) VALUES (?, ?, ?)",
                                [(inst, kind, json.dumps(body, ensure_ascii=False)) for kind, body in outgoing])
            self.db.execute("INSERT INTO done VALUES (?, ?, ?, ?)", (inst, call, json.dumps(answer, ensure_ascii=False), int(time.time())))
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

    def undo(self, inst: str, call: str) -> tuple[str, list[dict]] | None:
        """Puts back every row that call changed, in its place, or none: only if each is still as that call left it.
        Answers the act and the rows, `{"collection", "id"}`; None when it cannot be undone (any more)."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            got = self.db.execute("SELECT act, rows FROM undo WHERE inst=? AND call=?", (inst, call)).fetchone()
            rows = json.loads(got[1]) if got else []
            now = [self._stored(inst, coll, id) for coll, id, _, _ in rows]
            whole = bool(rows) and all((n and n[1]) == left for n, (_, _, _, left) in zip(now, rows))
            for (coll, id, before, left) in rows if whole else ():
                self._write(inst, coll, id, None)
                if before:                      # a revision nobody has seen: who holds the old one learns it changed
                    self.db.execute("INSERT INTO row VALUES (?, ?, ?, ?, ?, ?)", (before[0], inst, coll, id, max(before[1], left or 0) + 1, before[2]))
            self.db.execute("DELETE FROM undo WHERE inst=? AND call=?", (inst, call) if whole else ("", ""))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return (got[0], [{"collection": coll, "id": id} for coll, id, _, _ in rows]) if whole else None

    def last(self, inst: str) -> tuple[str, list[str]]:
        """The act of the last order that may be undone, and its calls: an order that reached several rows is `<order>/<n>` for each."""
        got = self.db.execute("SELECT call, act FROM undo WHERE inst=? ORDER BY rowid DESC", (inst,)).fetchall()
        order = got[0][0].partition("/")[0] if got else ""
        return (got[0][1] if got else ""), [c for c, _ in got if c.partition("/")[0] == order]

    def waiting(self) -> list[tuple[int, str, str, dict]]:
        """What was committed and is still to be delivered: `(number, installation, kind, body)`, in order."""
        return [(n, i, k, json.loads(b)) for n, i, k, b in self.db.execute("SELECT seq, inst, kind, body FROM outgoing ORDER BY seq")]

    def delivered(self, number: int) -> None:
        self.db.execute("DELETE FROM outgoing WHERE seq=?", (number,))
