"""memory/conversation_store.py — the conversation manager's storage: `conv_rows` and `conv_meta`, nothing else (V2-941).

Reached through the facade (`memory.api.conv`), never imported directly, and written by ONE thread: the
conversation's own (`nucleo/conversation_host/runtime.py`). The rules live in the `conversation` package; this module
only reads and writes rows, keyed by (account, the package's logical table, key), the row as JSON with its `state`
lifted out so a sweep reads what is in course and never the history.

A transaction is `memory.db.exclusive`: `BEGIN IMMEDIATE` on the shared connection and the lease's epoch compared at
its start — a process whose lease was taken writes nothing. Once it holds the write lock nobody can take the lease
until it commits, so the start is the only place to look. Inside it this thread
can neither open another one nor reach another store (`Database.cursor()` refuses), and it reads through the same
connection, so it sees what it wrote. Outside a transaction it reads through `query` (on a thread with an event loop:
its own read-only connection, which never waits for a writer).

Retention: `prune` deletes, in one bounded statement per table, rows in a FINAL state older than the horizon; a row
that is not final (a request still open, a reservation `claimed` or `submission_unknown`) stays until it ends.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import db as _db

#: per logical table, the states that end a row — what the prune may drop once old (declared data:
#: `conversation_final.json`; None: never pruned by state)
FINAL = {table: (tuple(states) if states is not None else None) for table, states in json.loads(
    (Path(__file__).with_name("conversation_final.json")).read_text(encoding="utf-8"))["final"].items()}
LEASE = "lease"


class StaleEpoch(Exception):
    """The lease was taken by another owner: this one writes nothing."""


class Conflict(Exception):
    """A key already used under another unique value."""


def _lease(conn, account: str) -> tuple[str, int] | None:
    r = conn.execute("SELECT value FROM conv_meta WHERE account=? AND key=?", (account, LEASE)).fetchone()
    if r is None:
        return None
    d = json.loads(r[0])
    return d["owner"], d["epoch"]


class Tx:
    """One transaction's view: get, put, compare-and-set, insert-unique, scan (by state), counters."""

    def __init__(self, conn, account: str, now_ms: int) -> None:
        self._c, self._a, self._now = conn, account, now_ms

    def get(self, table: str, key: str) -> dict | None:
        r = self._c.execute("SELECT row FROM conv_rows WHERE account=? AND tbl=? AND key=?",
                            (self._a, table, key)).fetchone()
        return json.loads(r[0]) if r else None

    def put(self, table: str, key: str, row: dict) -> None:
        self._c.execute("INSERT INTO conv_rows (account, tbl, key, state, updated_ms, row) VALUES (?,?,?,?,?,?) "
                        "ON CONFLICT (account, tbl, key) DO UPDATE SET state=excluded.state, "
                        "updated_ms=excluded.updated_ms, row=excluded.row",
                        (self._a, table, key, row.get("state"), self._now, json.dumps(row)))

    def cas(self, table: str, key: str, field_name: str, expect: Any, new: dict) -> bool:
        row = self.get(table, key)
        if (None if row is None else row.get(field_name)) != expect:
            return False
        self.put(table, key, {**(row or {}), **new})        # one transaction, one writer: the read is the compare
        return True

    def insert_unique(self, table: str, key: str, row: dict, unique: str) -> tuple[dict, bool]:
        r = self._c.execute("SELECT row FROM conv_rows WHERE account=? AND tbl=? AND uniq=?",
                            (self._a, table, unique)).fetchone()
        if r:
            return json.loads(r[0]), False
        if self.get(table, key) is not None:
            raise Conflict(f"{table}/{key} exists under another unique value")
        self._c.execute("INSERT INTO conv_rows (account, tbl, key, state, uniq, updated_ms, row) VALUES (?,?,?,?,?,?,?)",
                        (self._a, table, key, row.get("state"), unique, self._now, json.dumps(row)))
        return row, True

    def scan(self, table: str, states: tuple[str, ...] | None = None) -> list[tuple[str, dict]]:
        return scan(self._c.execute, self._a, table, states)

    def next_seq(self, name: str) -> int:
        key = f"seq:{name}"
        r = self._c.execute("SELECT value FROM conv_meta WHERE account=? AND key=?", (self._a, key)).fetchone()
        n = (int(r[0]) if r else 0) + 1
        self._c.execute("INSERT INTO conv_meta (account, key, value) VALUES (?,?,?) ON CONFLICT (account, key) "
                        "DO UPDATE SET value=excluded.value", (self._a, key, str(n)))
        return n


def scan(execute, account: str, table: str, states: tuple[str, ...] | None) -> list[tuple[str, dict]]:
    """By state, through `idx_conv_rows_state`: the rows in course, sorted here — an ORDER BY in the query made the
    planner walk the table's whole history by its key instead (measured: 2.8 ms against 0.05 ms at 60 000 rows)."""
    if states is None:
        rows = execute("SELECT key, row FROM conv_rows WHERE account=? AND tbl=?", (account, table))
    else:
        marks = ",".join("?" * len(states))
        rows = execute(f"SELECT key, row FROM conv_rows WHERE account=? AND tbl=? AND state IN ({marks})",
                       (account, table, *states))
    return sorted((k, json.loads(v)) for k, v in rows)


def recent(execute, account: str, table: str, n: int, kinds: tuple = (), since_ms: int = 0) -> list[tuple[str, dict]]:
    """The newest `n` rows of a table, newest first, through `idx_conv_rows_recent`: a window, never the history. With
    `kinds`, only rows of those kinds, written since `since_ms` — so a table where other kinds dominate (the world's
    events in the inbox) cannot push them out of the window."""
    marks = ",".join("?" * len(kinds))
    by_kind = f" AND updated_ms >= ? AND json_extract(row, '$.kind') IN ({marks})" if kinds else ""
    rows = execute(f"SELECT key, row FROM conv_rows WHERE account=? AND tbl=?{by_kind} ORDER BY updated_ms DESC, key "
                   "DESC LIMIT ?", (account, table, *((int(since_ms), *kinds) if kinds else ()), int(n)))
    return [(k, json.loads(v)) for k, v in rows]


class Reader:
    """Reads outside a transaction, query by query (on a thread with an event loop, by its read-only connection). The
    conversation's thread is the only writer of these rows, so between two of its transactions they hold still."""

    def __init__(self, account: str, db=None) -> None:
        self._a, self._db = account, db or _db.get_db()

    def _q(self, sql: str, args: tuple):
        return self._db.query(sql, args)

    def get(self, table: str, key: str) -> dict | None:
        r = self._q("SELECT row FROM conv_rows WHERE account=? AND tbl=? AND key=?", (self._a, table, key))
        return json.loads(r[0][0]) if r else None

    def scan(self, table: str, states: tuple[str, ...] | None = None) -> list[tuple[str, dict]]:
        return scan(self._q, self._a, table, states)

    def recent(self, table: str, n: int, kinds: tuple = (), since_ms: int = 0) -> list[tuple[str, dict]]:
        return recent(self._q, self._a, table, n, kinds, since_ms)


def acquire(account: str, owner: str, db=None) -> int:
    """A new epoch for this owner: whoever held the account is fenced from now on."""
    with _db.exclusive(db or _db.get_db()) as conn:
        prev = _lease(conn, account)
        epoch = (prev[1] if prev else 0) + 1
        conn.execute("INSERT INTO conv_meta (account, key, value) VALUES (?,?,?) ON CONFLICT (account, key) DO UPDATE "
                     "SET value=excluded.value", (account, LEASE, json.dumps({"owner": owner, "epoch": epoch})))
    return epoch


def current(account: str, db=None) -> tuple[str, int] | None:
    r = (db or _db.get_db()).query_one("SELECT value FROM conv_meta WHERE account=? AND key=?", (account, LEASE))
    if r is None:
        return None
    d = json.loads(r[0])
    return d["owner"], d["epoch"]


@contextmanager
def tx(account: str, owner: str, epoch: int, now_ms: int, db=None) -> Iterator[Tx]:
    """One transaction under a lease: refused (StaleEpoch) when the lease is not current. It is checked under the
    write lock, which holds until the commit: no other writer can take the lease in between."""
    with _db.exclusive(db or _db.get_db()) as conn:
        if _lease(conn, account) != (owner, epoch):
            raise StaleEpoch(f"{account}: epoch {epoch} is not current")
        yield Tx(conn, account, now_ms)


def wipe(account: str, db=None) -> int:
    """Every row of ONE account — a disposable engine's reset between two isolated test conversations
    (`/api/debug/conversation/reset`, refused outside a sandbox). Returns how many rows went.

    The lease is NOT forgotten: it is fenced (no owner) at its epoch, so the next manager takes the next epoch and mints
    its ids in a space of its own — an id never names two conversations of one engine, and a manager still running
    from before the reset is refused at its next write."""
    d = db or _db.get_db()
    with _db.exclusive(d) as conn:
        prev = _lease(conn, account)
        n = conn.execute("DELETE FROM conv_rows WHERE account=?", (account,)).rowcount
        conn.execute("DELETE FROM conv_meta WHERE account=? AND key != ?", (account, LEASE))
        if prev is not None:
            conn.execute("UPDATE conv_meta SET value=? WHERE account=? AND key=?",
                         (json.dumps({"owner": "", "epoch": prev[1]}), account, LEASE))
    return n


def read_all(account: str, db=None) -> dict[str, dict[str, dict]]:
    """Every row of the account, by table — one coherent read for a snapshot (the prune bounds it)."""
    out: dict[str, dict[str, dict]] = {}
    for r in (db or _db.get_db()).query("SELECT tbl, key, row FROM conv_rows WHERE account=? ORDER BY updated_ms, key",
                                        (account,)):
        out.setdefault(r[0], {})[r[1]] = json.loads(r[2])
    return out


def prune(max_age_days: int, now_ms: int, db=None) -> int:
    """Drop what is final and older than the horizon — one bounded statement per table; never a row in course.
    `interventions` and `evidence` end by age alone (their rows carry no state to wait for)."""
    cut, gone = now_ms - max_age_days * 86_400_000, 0
    d = db or _db.get_db()
    with d.cursor() as cur:
        for table, final in FINAL.items():
            if final is None:
                cur.execute("DELETE FROM conv_rows WHERE tbl=? AND updated_ms < ?", (table, cut))
            elif final:
                marks = ",".join("?" * len(final))
                cur.execute(f"DELETE FROM conv_rows WHERE tbl=? AND updated_ms < ? AND state IN ({marks})",
                            (table, cut, *final))
            else:
                continue
            gone += cur.rowcount
    return gone
