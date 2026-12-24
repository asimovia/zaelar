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

    def commit(self, inst: str, call: str, changes: dict, outgoing: list[tuple[str, dict]], answer: dict) -> None:
        """`changes`: `(collection, id)` → the whole row, or None when it goes."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for (coll, id), row in changes.items():
                if row is None:
                    self.db.execute("DELETE FROM row WHERE inst=? AND coll=? AND id=?", (inst, coll, id))
                    continue
                body = json.dumps({k: v for k, v in row.items() if k not in ("id", "rev")}, ensure_ascii=False)
                self.db.execute("INSERT INTO row (inst, coll, id, rev, body) VALUES (?, ?, ?, ?, ?) ON CONFLICT (inst, coll, id) "
                                "DO UPDATE SET rev=excluded.rev, body=excluded.body", (inst, coll, id, row["rev"], body))
            self.db.executemany("INSERT INTO outgoing (inst, kind, body) VALUES (?, ?, ?)",
                                [(inst, kind, json.dumps(body, ensure_ascii=False)) for kind, body in outgoing])
            self.db.execute("INSERT INTO done VALUES (?, ?, ?, ?)", (inst, call, json.dumps(answer, ensure_ascii=False), int(time.time())))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def waiting(self) -> list[tuple[int, str, str, dict]]:
        """What was committed and is still to be delivered: `(number, installation, kind, body)`, in order."""
        return [(n, i, k, json.loads(b)) for n, i, k, b in self.db.execute("SELECT seq, inst, kind, body FROM outgoing ORDER BY seq")]

    def delivered(self, number: int) -> None:
        self.db.execute("DELETE FROM outgoing WHERE seq=?", (number,))
