"""The files a widget holds: a photo it fetched, a file he picked, what came with a letter.

A blob is of the installation it came in for, and this table is what says so: an id written in a row proves nothing. Its bytes
are in a file named by its id, never by the name it came with. They are checked again when they leave.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from widgets._host import outbox, schema as S
from widgets._host.ctx import Refused

CAME = S.DATA["blob_from"]                      # the only roads in
MOST = S.LIMITS["fetch_blob"][0]
TABLE = """
CREATE TABLE IF NOT EXISTS blob (id TEXT PRIMARY KEY, inst TEXT NOT NULL, digest TEXT NOT NULL, type TEXT NOT NULL, name TEXT NOT NULL,
  bytes INTEGER NOT NULL, width INTEGER, height INTEGER, came TEXT NOT NULL, named INTEGER NOT NULL);
"""


class Blobs:
    def __init__(self, store, folder: Path):
        self.store, self.folder = store, folder

    def enter(self, inst: str, data: bytes, came: str, now: int, *, type: str, name: str = "", size: tuple[int, int] | None = None) -> dict:
        """Keeps the bytes for that installation and answers their handle."""
        if came not in CAME:
            raise ValueError(f"a blob comes by {', '.join(CAME)}")
        if len(data) > MOST:
            raise ValueError(f"a blob has {MOST} bytes at most")
        id = self.store.mint()
        self.folder.mkdir(parents=True, exist_ok=True)
        part = self.folder / f"{id}.part"
        part.write_bytes(data)
        os.replace(part, self.folder / id)          # first the file: a row never names one that is not whole
        with self.store.lock:
            self.store.db.execute("INSERT INTO blob VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                  (id, inst, hashlib.sha256(data).hexdigest(), type, name, len(data), *(size or (None, None)), came, now))
        return self.handle(inst, id)

    def _of(self, inst: str, id: str, what: str) -> dict:
        with self.store.lock:
            at = self.store.db.execute(f"SELECT {what} FROM blob WHERE id=? AND inst=?", (id if isinstance(id, str) else "", inst))
            got = at.fetchone()
        if got is None:
            raise Refused("that blob is not one of its own")
        return dict(zip((column[0] for column in at.description), got))

    def handle(self, inst: str, id: str) -> dict:
        return {"blob": id, **self._of(inst, id, "type, name, bytes, width, height")}

    def read(self, inst: str, id: str) -> bytes:
        """The bytes, the same that came in. For whoever serves them or sends them out."""
        digest = self._of(inst, id, "digest")["digest"]
        try:
            data = (self.folder / id).read_bytes()
        except OSError:
            data = b""
        if hashlib.sha256(data).hexdigest() != digest:
            raise Refused("that blob is not what it was when it came in")
        return data

    def tidy(self, inst: str, now: int, keep_s: int) -> int:
        """Lets go of what no row of its own has named for `keep_s` seconds; what has not been delivered counts as naming it."""
        with self.store.lock:
            db = self.store.db
            db.execute("UPDATE blob SET named=? WHERE inst=? AND (EXISTS (SELECT 1 FROM row WHERE row.inst=blob.inst AND instr(row.body, blob.id))"
                       " OR EXISTS (SELECT 1 FROM outgoing WHERE outgoing.inst=blob.inst AND instr(outgoing.body, blob.id))"
                       f" OR EXISTS (SELECT 1 FROM part WHERE part.inst=blob.inst AND part.state IN ({outbox.OPEN}) AND instr(part.body, blob.id)))", (now, inst))
            gone = [id for id, in db.execute("SELECT id FROM blob WHERE inst=? AND named<=?", (inst, now - keep_s))]
            db.executemany("DELETE FROM blob WHERE id=?", [(id,) for id in gone])
        for id in gone:
            (self.folder / id).unlink(missing_ok=True)
        return len(gone)
