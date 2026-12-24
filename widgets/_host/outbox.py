"""What leaves for somebody else, or touches something of his outside: one part for each thing, and what became of it.

    prepared → reserved → recorded → accepted → verified
        ↘ cancelled ↙         ↘ rejected
                              ↘ uncertain → accepted, when what was looked for is found

`recorded` is written before the network is touched, with the id the mail will carry. So a part that was recorded and never
answered may have left: it is `uncertain`, never `rejected`, and nothing here sends it again. Only his express order does, once.
"""
from __future__ import annotations

import hashlib
import json

PREPARED, RESERVED, RECORDED, ACCEPTED, VERIFIED = "prepared", "reserved", "recorded", "accepted", "verified"
CANCELLED, REJECTED, UNCERTAIN = "cancelled", "rejected", "uncertain"
#: state → the states it may come from. What is not here does not happen: a late receipt never takes back an acceptance
FROM = {RESERVED: (PREPARED,), RECORDED: (RESERVED,), CANCELLED: (PREPARED, RESERVED), ACCEPTED: (RECORDED, UNCERTAIN),
        REJECTED: (RECORDED,), UNCERTAIN: (RECORDED,), VERIFIED: (ACCEPTED,)}
#: what is still to be settled, as SQL says it
OPEN = ", ".join(f"'{s}'" for s in (PREPARED, RESERVED, RECORDED, UNCERTAIN))
TABLE = """
CREATE TABLE IF NOT EXISTS part (id TEXT PRIMARY KEY, inst TEXT NOT NULL, ord TEXT NOT NULL, n INTEGER NOT NULL, act TEXT NOT NULL,
  op TEXT NOT NULL, of TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, mark TEXT NOT NULL,
  error TEXT NOT NULL, looked INTEGER, again TEXT UNIQUE, at INTEGER NOT NULL, UNIQUE (inst, ord, n));
"""
_READ = ("id", "act", "op", "of", "digest", "state", "mark", "error", "looked", "again", "at")


def digest(op: str, body: dict) -> str:
    """What he is shown and what leaves are the same when this is the same."""
    return hashlib.sha256(json.dumps([op, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Outbox:
    def __init__(self, store):
        self.store = store

    def prepare(self, inst: str, order: str, act: str, parts: list[tuple[str, dict]], now: int, of: str = "") -> list[str]:
        """The ids of the parts of that order, new or the ones it already has: an order that arrives twice prepares once.
        `of`: the row they come from, a draft. None are made while that row has a part that left or may have left."""
        with self.store.lock:
            db = self.store.db
            db.execute("BEGIN IMMEDIATE")
            try:
                ids = [id for id, in db.execute("SELECT id FROM part WHERE inst=? AND ord=? ORDER BY n", (inst, order))]
                busy = of and db.execute(f"SELECT 1 FROM part WHERE inst=? AND of=? AND state NOT IN ('{CANCELLED}', '{REJECTED}')", (inst, of)).fetchone()
                if not ids and not busy:
                    ids = [self._new(inst, order, n, act, op, of, body, now) for n, (op, body) in enumerate(parts)]
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return ids

    def _new(self, inst, order, n, act, op, of, body, now, again=None) -> str:
        id = self.store.mint()
        self.store.db.execute("INSERT INTO part VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', NULL, ?, ?)",
                              (id, inst, order, n, act, op, of, json.dumps(body, ensure_ascii=False), digest(op, body), PREPARED, again, now))
        return id

    def _move(self, id: str, to: str, now: int, also: str = "", **set) -> bool:
        """One conditional write: of two that compete for a part, one wins."""
        names = "".join(f", {k}=?" for k in set)
        with self.store.lock:
            return bool(self.store.db.execute(f"UPDATE part SET state=?, at=?{names} WHERE id=? AND state IN ({', '.join('?' * len(FROM[to]))}){also}",
                                              (to, now, *set.values(), id, *FROM[to])).rowcount)

    def reserve(self, id: str, shown: str, now: int) -> bool:
        """His yes, for exactly what he was shown: `shown` is its digest."""
        return (self.read(id) or {}).get("digest") == shown and self._move(id, RESERVED, now)

    def cancel(self, id: str, now: int) -> bool:
        """False when it is too late: it left, or it may have."""
        return self._move(id, CANCELLED, now)

    def record(self, id: str, mark: str, now: int) -> bool:
        """The last thing before the network. `mark`: what it can be found by afterwards. False: it does not leave."""
        if not mark:
            raise ValueError("a part that leaves says what it can be found by")
        return self._move(id, RECORDED, now, mark=mark)

    def settle(self, id: str, state: str, now: int, error: str = "") -> bool:
        """What came back: accepted, rejected before any effect, or uncertain; or verified, when what it did was seen."""
        if state not in (ACCEPTED, REJECTED, UNCERTAIN, VERIFIED):
            raise ValueError(f"nothing comes back `{state}`")
        return self._move(id, state, now, error=error)

    def woke(self, now: int) -> int:
        """At the start: what was recorded by a process that is no longer there may have left."""
        with self.store.lock:
            return self.store.db.execute("UPDATE part SET state=?, error='interrupted', at=? WHERE state=?", (UNCERTAIN, now, RECORDED)).rowcount

    def looked(self, id: str, found: bool | None, now: int) -> bool:
        """An uncertain part was looked for by its mark. Found, it is accepted. Not found (False, and when), or not readable (None), it stays."""
        if found:
            return self._move(id, ACCEPTED, now, error="")
        if found is False:
            with self.store.lock:
                self.store.db.execute("UPDATE part SET looked=? WHERE id=? AND state=?", (now, id, UNCERTAIN))
        return False

    def again(self, id: str, order: str, now: int) -> str:
        """His express order to send an uncertain one again, knowing it may arrive twice: a new part, once. '' when it cannot be."""
        with self.store.lock:
            made = self.store.db.execute("SELECT id, ord FROM part WHERE again=?", (id,)).fetchone()
            got = self.store.db.execute("SELECT inst, act, op, of, body FROM part WHERE id=? AND state=?", (id, UNCERTAIN)).fetchone()
            if made or got is None:
                return made[0] if made and made[1] == order else ""
            inst, act, op, of, body = got
            return self._new(inst, order, 0, act, op, of, json.loads(body), now, again=id)

    def read(self, id: str) -> dict | None:
        """The part, whole."""
        with self.store.lock:
            got = self.store.db.execute(f"SELECT {', '.join(_READ)}, inst, body FROM part WHERE id=?", (id,)).fetchone()
        return got and {**dict(zip(_READ, got)), "inst": got[-2], "part": json.loads(got[-1])}

    def of(self, inst: str, state: str = "") -> list[dict]:
        """The parts of an installation, the oldest first; those in one state, if it is given."""
        with self.store.lock:
            ids = [id for id, in self.store.db.execute("SELECT id FROM part WHERE inst=? AND ? IN ('', state) ORDER BY rowid", (inst, state))]
            return [self.read(id) for id in ids]
