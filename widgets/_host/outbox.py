"""What leaves for somebody else, or touches something of his outside: one part for each thing, and what became of it.

    prepared → reserved → recorded → accepted → verified
        ↘ cancelled ↙         ↘ rejected
                              ↘ uncertain → accepted, when what was looked for is found
                                         ↘ ended, by his word: nobody ever knew

`recorded` is written before the network is touched, with the id the mail will carry. So a part that was recorded and never
answered may have left: it is `uncertain`, never `rejected`, and nothing here sends it again. Only his express order does, once.
"""
from __future__ import annotations

import hashlib
import json

PREPARED, RESERVED, RECORDED, ACCEPTED, VERIFIED = "prepared", "reserved", "recorded", "accepted", "verified"
CANCELLED, REJECTED, UNCERTAIN, ENDED = "cancelled", "rejected", "uncertain", "ended"
#: state → the states it may come from. What is not here does not happen: a late receipt never takes back an acceptance
FROM = {RESERVED: (PREPARED,), RECORDED: (RESERVED,), CANCELLED: (PREPARED, RESERVED), ACCEPTED: (RECORDED, UNCERTAIN, ENDED),
        REJECTED: (RECORDED, UNCERTAIN), UNCERTAIN: (RECORDED,), VERIFIED: (ACCEPTED,), ENDED: (UNCERTAIN,)}
#: what is still to be settled, as SQL says it
OPEN = ", ".join(f"'{s}'" for s in (PREPARED, RESERVED, RECORDED, UNCERTAIN))
TABLE = """
CREATE TABLE IF NOT EXISTS part (id TEXT PRIMARY KEY, inst TEXT NOT NULL, ord TEXT NOT NULL, n INTEGER NOT NULL, act TEXT NOT NULL,
  op TEXT NOT NULL, of TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, mark TEXT NOT NULL,
  error TEXT NOT NULL, refused TEXT NOT NULL, looked INTEGER, again TEXT, at INTEGER NOT NULL, mail BLOB, told TEXT NOT NULL DEFAULT '',
  looks INTEGER NOT NULL DEFAULT 0, via TEXT NOT NULL DEFAULT '', UNIQUE (inst, ord, n));
"""
NOT_NEEDED = "not_needed"               # why a second try that waited was cancelled: the first had left
_NOTHING_LEFT = f"('{CANCELLED}', '{REJECTED}')"


def digest(op: str, body: dict) -> str:
    """What he is shown and what leaves are the same when this is the same."""
    return hashlib.sha256(json.dumps([op, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Outbox:
    def __init__(self, store):
        self.store = store

    def prepare(self, inst: str, order: str, act: str, parts: list[tuple[str, dict]], now: int, of: str = "",
                via: str = "") -> list[str]:
        """The ids of the parts of that order, new or the ones it already has: an order that arrives twice prepares once.
        `of`: the row they come from, a draft. None are made while that row has a part he said yes to, that left or may have left;
        one he had not answered yet gives way to the new order, which says the draft as it is now. `via`: the connector they leave by."""
        with self.store.lock:
            db = self.store.db
            db.execute("BEGIN IMMEDIATE")
            try:
                ids = [id for id, in db.execute("SELECT id FROM part WHERE inst=? AND ord=? ORDER BY n", (inst, order))]
                if of and not ids:
                    db.execute("UPDATE part SET state=?, at=? WHERE inst=? AND of=? AND state=?", (CANCELLED, now, inst, of, PREPARED))
                busy = of and db.execute(f"SELECT 1 FROM part WHERE inst=? AND of=? AND state NOT IN {_NOTHING_LEFT} AND state!='{ENDED}'", (inst, of)).fetchone()
                if not ids and not busy:
                    ids = [self._new(inst, order, n, act, op, of, body, now, via) for n, (op, body) in enumerate(parts)]
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return ids

    def _new(self, inst, order, n, act, op, of, body, now, via, again=None) -> str:
        id = self.store.mint()
        self.store.db.execute("INSERT INTO part VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', '[]', NULL, ?, ?, NULL, '', 0, ?)",
                              (id, inst, order, n, act, op, of, json.dumps(body, ensure_ascii=False), digest(op, body), PREPARED, again, now, via))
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

    def cancel(self, id: str, now: int, error: str = "") -> bool:
        """False when it is too late: it left, or it may have."""
        with self.store.lock:
            done = self._move(id, CANCELLED, now, error=error)
            if done:
                self._let_go(id, CANCELLED)
            return done

    def _spare(self, firsts: list[str], now: int, error: str) -> None:
        """The second tries of these that still wait do not leave."""
        for i, in self.store.db.execute(f"SELECT id FROM part WHERE again IN ({', '.join('?' * len(firsts))})", firsts).fetchall():
            self._move(i, CANCELLED, now, error=error)

    def leaving(self, id: str) -> tuple[str, bytes] | None:
        """What one that sends another again has to leave with: the mark and the mail of the first. None: it is not one of those."""
        with self.store.lock:
            first = self.store.db.execute("SELECT o.mark, o.mail, o.op=part.op AND o.body=part.body FROM part JOIN part AS o ON o.id=part.again"
                                          " WHERE part.id=?", (id,)).fetchone()
        if first and not first[2]:
            raise ValueError("what is sent again says the same as the first")
        return first and first[:2]

    def record(self, id: str, mark: str, now: int, mail: bytes | None = None) -> bool:
        """The last thing before the network. `mark`: what it can be found by afterwards, its own. One that is sent again keeps the mark
        of the first, so that who receives both may see they are the same; and nothing else may have it, since only that one says
        the same. `mail`: what leaves, whole, when it is a mail; kept until its end is known. False: it does not leave."""
        with self.store.lock:
            db = self.store.db
            first = self.leaving(id)
            if not mark or (first != (mark, mail) if first else db.execute("SELECT 1 FROM part WHERE mark=?", (mark,)).fetchone()):
                raise ValueError("a part that leaves has a mark of its own, or that of the one it sends again")
            return self._move(id, RECORDED, now, mark=mark, mail=None if first else mail)

    def settle(self, id: str, state: str, now: int, error: str = "", refused: list[str] = ()) -> bool:
        """What came back: accepted, rejected before any effect, or uncertain; or verified, when what it did was seen. An answer that
        comes late ends the doubt too, but a refusal does not when the second try may have left. Accepted, one that waited to repeat it is cancelled.
        `refused`: of a part that was accepted, those it was not accepted for."""
        if state not in (ACCEPTED, REJECTED, UNCERTAIN, VERIFIED):
            raise ValueError(f"nothing comes back `{state}`")
        with self.store.lock:
            if state == REJECTED and self.store.db.execute("SELECT 1 FROM part WHERE again=? AND state IN (?, ?, ?, ?)",
                                                           (id, RECORDED, ACCEPTED, VERIFIED, UNCERTAIN)).fetchone():
                return False
            moved = self._move(id, state, now, error=error, **({"refused": json.dumps(list(refused))} if state == ACCEPTED else {}))
            if moved and state != UNCERTAIN:
                self._let_go(id, state)
                if state == ACCEPTED:
                    self._spare([id], now, NOT_NEEDED)
            return moved

    def _let_go(self, id: str, state: str) -> None:
        """A mail is not kept when it is known to have left, when he ended it, or when neither it nor its second try is still to end."""
        db, same = self.store.db, "COALESCE(again, id)=(SELECT COALESCE(again, id) FROM part WHERE id=?)"
        if state in (ACCEPTED, ENDED) or not db.execute(f"SELECT 1 FROM part WHERE {same} AND state IN ({OPEN})", (id,)).fetchone():
            db.execute(f"UPDATE part SET mail=NULL WHERE mail IS NOT NULL AND {same}", (id,))

    def of_order(self, inst: str, order: str) -> list[dict]:
        with self.store.lock:
            return [self.read(id) for id, in self.store.db.execute("SELECT id FROM part WHERE inst=? AND ord=? ORDER BY n", (inst, order)).fetchall()]

    def untold(self, inst: str) -> list[dict]:
        """Those that ended, or became uncertain, and whoever has to know has not been told."""
        return [p for p in self.of(inst) if p["state"] not in (PREPARED, RESERVED, RECORDED, p["told"])]

    def tell(self, id: str, state: str) -> None:
        with self.store.lock:
            self.store.db.execute("UPDATE part SET told=? WHERE id=?", (state, id))

    def look(self, id: str, times: int) -> None:
        """How many times it was looked for; one more than there are looks, when he was asked about it too."""
        with self.store.lock:
            self.store.db.execute("UPDATE part SET looks=? WHERE id=?", (times, id))

    def woke(self, now: int) -> int:
        """At the start: what was recorded by a process that is no longer there may have left."""
        with self.store.lock:
            return self.store.db.execute("UPDATE part SET state=?, error='interrupted', at=? WHERE state=?", (UNCERTAIN, now, RECORDED)).rowcount

    def looked(self, id: str, found: bool | None, now: int) -> bool:
        """An uncertain part was looked for by its mark. Found, it is accepted, and so is every uncertain one with that mark: it does not
        say which of them left. One that was to send it again and has not left is cancelled: there is no doubt any more.
        Not found (False, and when), or not readable (None), it stays."""
        if found:
            with self.store.lock:
                db = self.store.db
                same = [i for i, in db.execute("SELECT id FROM part WHERE mark=(SELECT mark FROM part WHERE id=?)", (id,))]
                done = [i for i in same if self._move(i, ACCEPTED, now, f" AND state='{UNCERTAIN}'", error="")]
                if done:
                    self._let_go(id, ACCEPTED)
                self._spare(done, now, NOT_NEEDED)
            return id in done
        if found is False:
            with self.store.lock:
                self.store.db.execute("UPDATE part SET looked=? WHERE id=? AND state=?", (now, id, UNCERTAIN))
        return False

    def end(self, id: str, counted: bool, now: int) -> bool:
        """His word on one nobody knows about: he counts it as sent, or drops it. What was kept to send it and its draft are let go, a
        second try that waits is cancelled, and it is still not said that it arrived or did not. A late receipt is taken."""
        with self.store.lock:
            db = self.store.db
            same = [i for i, in db.execute("SELECT id FROM part WHERE state=? AND mark=(SELECT mark FROM part WHERE id=? AND state=?)", (UNCERTAIN, id, UNCERTAIN))]
            on_its_way = db.execute(f"SELECT 1 FROM part WHERE state=? AND again IN ({', '.join('?' * len(same))})", (RECORDED, *same)).fetchone()
            if not same or on_its_way:
                return False
            for i in same:
                self._move(i, ENDED, now, error="counted" if counted else "dropped")
                self._let_go(i, ENDED)
            self._spare(same, now, "")
            return True

    def again(self, id: str, order: str, now: int) -> str:
        """His express order to send an uncertain one again, knowing it may arrive twice: a new part, once, and never of one
        that was itself a second try. '' when it cannot be. One that ended with nothing sent does not count: he may order it again."""
        with self.store.lock:
            made = self.store.db.execute(f"SELECT id, ord FROM part WHERE again=? AND (state NOT IN {_NOTHING_LEFT} OR ord=?)", (id, order)).fetchone()
            got = self.store.db.execute("SELECT inst, act, op, of, body, via FROM part WHERE id=? AND state=? AND again IS NULL", (id, UNCERTAIN)).fetchone()
            if made or got is None:
                return made[0] if made and made[1] == order else ""
            inst, act, op, of, body, via = got
            [n] = self.store.db.execute("SELECT COALESCE(MAX(n) + 1, 0) FROM part WHERE inst=? AND ord=?", (inst, order)).fetchone()
            return self._new(inst, order, n, act, op, of, json.loads(body), now, via, again=id)

    def read(self, id: str) -> dict | None:
        """The part, whole."""
        with self.store.lock:
            at = self.store.db.execute("SELECT id, ord, act, op, of, digest, state, mark, error, looked, again, at, told, looks, via, inst, refused, body AS part"
                                       " FROM part WHERE id=?", (id,))
            got = at.fetchone()
        it = got and dict(zip((column[0] for column in at.description), got))
        return it and {**it, "refused": json.loads(it["refused"]), "part": json.loads(it["part"])}

    def of(self, inst: str, state: str = "") -> list[dict]:
        """The parts of an installation, the oldest first; those in one state, if it is given."""
        with self.store.lock:
            ids = [id for id, in self.store.db.execute("SELECT id FROM part WHERE inst=? AND ? IN ('', state) ORDER BY rowid", (inst, state))]
            return [self.read(id) for id in ids]
