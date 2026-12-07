"""memory/db.py — SQLite connection for central memory (V2-002).

A **single file** `zaelar.db` (WAL) shared with the durable bus log (`bus/log.py` uses the same path). No server or
broker. This module:

  - resolves the path (`db_path()`, `ZAELAR_DB` override; default `memory/_data/zaelar.db`, gitignored),
  - opens the connection in **WAL** (`synchronous=NORMAL`) so reads can happen while writes happen,
  - loads the **sqlite-vec** extension (best-effort -> `Database.vec_available`; if missing, memory degrades to
    FTS/keyword-only search without breaking),
  - creates the schema (`memory/schema/`) idempotently and tracks the version in `PRAGMA user_version`.

**Concurrency**: zaelar is one process with two loops (uvicorn + LiveKit job-thread). The ONLY writer is the queue
(`memory/writer.py`); readers (retriever/state) go direct. We share ONE connection (`check_same_thread=False`)
serialized by a `threading.RLock`: at our scale (one user, tens of thousands of memories) hold times are sub-ms, and
it avoids traps from sharing a `sqlite3.Connection` across threads.

**The event loop reads on its own connection** (INI-042 #34). A `SELECT` from a thread that runs an event loop goes
through a READ-ONLY connection of that thread (`_reader`): a WAL reader waits neither for the lock above nor for
SQLite's writer, so a write that is slow in another thread (a busy database, a checkpoint) no longer stops the loop
at its next read. It sees what is COMMITTED — what it saw before, once the writer had let go. Inside its own
`cursor()` block the loop still reads the shared connection, so it sees its own uncommitted rows; anything that is not
a `SELECT`, and any read the read-only connection refuses, goes to the shared one.
"""
import asyncio
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from . import schema as _schema
from .lock_watch import WatchedLock
from nucleo import workspace as _workspace

logger = logging.getLogger("zaelar.memory.db")
#: the rollback of v16's one deletion (INI-084): the entries' concept edges, back from where v16 kept them
RESTORE_V16 = ("INSERT OR IGNORE INTO edges (from_id, to_id, type, weight) "
               "SELECT from_id, to_id, type, weight FROM edges_v16_about")


def db_path() -> Path:
    """Shared SQLite file path. Override with `ZAELAR_DB` (power-user/headless/tests); default
    `<workspace>/memory/_data/zaelar.db` (gitignored) — `<workspace>` is the repo root unless `ZAELAR_WORKSPACE`
    points to a mounted volume (e.g. a container deployment) — without that env var this is BYTE-IDENTICAL to the
    previous path. Directory is created lazily. SAME path as `bus/log.py`."""
    env = os.getenv("ZAELAR_DB")
    if env:
        return Path(env)
    return _workspace.root() / "memory" / "_data" / "zaelar.db"


def _try_load_vec(conn: sqlite3.Connection) -> bool:
    """Load the sqlite-vec extension into the connection. Best-effort -> returns whether it is available."""
    try:
        import sqlite_vec  # noqa
    except Exception:
        return False
    try:
        conn.enable_load_extension(True)
    except (AttributeError, sqlite3.OperationalError):
        return False
    try:
        sqlite_vec.load(conn)
        conn.execute("SELECT vec_version()").fetchone()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.enable_load_extension(False)
        except Exception:
            pass


def _has_fts5(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _fts5_probe USING fts5(x)")
        conn.execute("DROP TABLE IF EXISTS _fts5_probe")
        return True
    except sqlite3.OperationalError:
        return False


class Database:
    """Wrapper around the `zaelar.db` connection. Usually the `get_db()` singleton is used."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = WatchedLock()     # names its holder when somebody waits (`memory/lock_watch.py`)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        # SQLite `lower()` is ASCII-ONLY, so accented uppercase letters do NOT match Python `.lower()`. Any
        # case-insensitive comparison over names with accents/Spanish enye would silently fail. `pylower` applies
        # Python Unicode semantics in SQL so both sides match.
        try:
            self.conn.create_function(
                "pylower", 1, lambda s: s.lower() if isinstance(s, str) else s, deterministic=True)
        except Exception:
            pass
        try:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
        except Exception:
            pass
        self.vec_available = _try_load_vec(self.conn)
        self.fts_available = _has_fts5(self.conn)
        # one read-only connection per event-loop thread, each with its own lock: `close` waits for a read in flight
        self._readers: dict[int, tuple[sqlite3.Connection, threading.Lock] | None] = {}
        self._migrate()

    # ── the event loop's read-only connection ────────────────────────────────────────────────────────────
    def _open_reader(self) -> sqlite3.Connection | None:
        try:
            conn = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.create_function("pylower", 1, lambda s: s.lower() if isinstance(s, str) else s, deterministic=True)
            if self.vec_available:
                _try_load_vec(conn)
            conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            return conn
        except Exception as e:  # noqa: BLE001 — without it the loop reads the shared connection, as before
            logger.warning(f"memory db: no read-only connection for the event loop ({e!r}); it reads the shared one")
            return None

    def _reader(self, sql: str) -> tuple[sqlite3.Connection, threading.Lock] | None:
        """The calling thread's read-only connection, when `sql` is a SELECT, the thread runs an event loop and it
        holds no transaction of its own on the shared connection; else None (the shared connection, under the lock)."""
        if asyncio._get_running_loop() is None or self._lock.held_by_me() or sql.lstrip()[:6].upper() != "SELECT":
            return None
        tid = threading.get_ident()
        if tid not in self._readers:
            conn = self._open_reader()
            self._readers[tid] = (conn, threading.Lock()) if conn is not None else None
        return self._readers[tid]

    def _read(self, sql: str, params, one: bool):
        reader = self._reader(sql)
        if reader is not None:
            try:
                with reader[1]:
                    cur = reader[0].execute(sql, params)
                    return cur.fetchone() if one else cur.fetchall()
            except sqlite3.Error as e:      # refused there (a function that writes, a table it cannot see): ask the shared one
                logger.debug(f"memory db: read-only connection refused a read ({e!r}); reading the shared one")
        with self._lock:
            cur = self.conn.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()

    # ── migrations / schema ──────────────────────────────────────────────────────────────────────────────
    def _migrate(self):
        with self._lock:
            cur = self.conn.execute("PRAGMA user_version").fetchone()
            version = cur[0] if cur else 0
            # V2-859 T563: the V2-594 `workflows` table is the playbook's ROUTE — same rows, same meaning, new name.
            # Renamed in place before the DDL so an existing install keeps what it learned; idempotent, no version.
            have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "workflows" in have and "playbook_routes" not in have:
                self.conn.execute("ALTER TABLE workflows RENAME TO playbook_routes")
                self.conn.execute("DROP INDEX IF EXISTS idx_workflows_domain")
            for stmt in _schema.BASE_DDL:
                self.conn.execute(stmt)
            if self.vec_available:
                # provider-driven dim (V2-031): vec table is created with the ACTIVE embedding dim (embeddinggemma
                # 768 / bge-m3·e5-large 1024...). IF NOT EXISTS preserves the existing one -> a model change requires
                # `memory/reembed.py` (drop+recreate), flagged by `reembed.check()` at startup. Lazy import.
                from . import embeddings as _emb
                self.conn.execute(_schema.vec_memories_ddl(_emb.dim()))
                self.conn.execute(_schema.vec_paraphrases_ddl(_emb.dim()))  # V2-031 T2
            if self.fts_available:
                self.conn.execute(_schema.FTS_MEMORIES)
                self.conn.execute(_schema.FTS_TASKS)     # V2-728 — standalone, see memory/schema/ledgers.py
            # v1->v2 (V2-013): memory is a PILL — add `slot`/`meta` if missing (idempotent, non-destructive ALTER;
            # SQLite has no ADD COLUMN IF NOT EXISTS -> inspect existing columns first).
            cols = {r[1] for r in self.conn.execute("PRAGMA table_info(memories)").fetchall()}
            for name, stmt in _schema.MEMORIES_V2_COLUMNS:
                if name not in cols:
                    self.conn.execute(stmt)
            for stmt in _schema.MEMORIES_V2_INDEXES:   # indexes depending on v2 columns (after ALTER)
                self.conn.execute(stmt)
            # v4->v5 (V2-111 §9.2): bi-temporal columns + one-time backfill. `valid_at` defaults to `created`
            # for rows written before this column existed — the honest assumption ("we learned it when we
            # wrote it") rather than leaving it NULL, which would make `as_of()` silently skip old rows.
            # `invalidated_at` is NOT backfilled (see memory/schema/memories.py: no reliable source for it).
            had_valid_at = "valid_at" in cols
            for name, stmt in _schema.MEMORIES_V5_COLUMNS:
                if name not in cols:
                    self.conn.execute(stmt)
            if not had_valid_at:
                self.conn.execute("UPDATE memories SET valid_at = created WHERE valid_at IS NULL")
            for stmt in _schema.MEMORIES_V5_INDEXES:
                self.conn.execute(stmt)
            ecols = {r[1] for r in self.conn.execute("PRAGMA table_info(edges)").fetchall()}
            for have_cols, steps in ((cols, _schema.MEMORIES_V16_COLUMNS), (ecols, _schema.EDGES_V16_COLUMNS)):
                for name, stmt in steps:     # v15->v16 (INI-084): an entry's interval, an edge's provenance
                    if name not in have_cols:
                        self.conn.execute(stmt)
            for stmt in _schema.MEMORIES_V16_INDEXES:
                self.conn.execute(stmt)
            if version < 16:     # a piece's entry hangs no concept hub: its old `about` edges go (once)
                self._unhang_entries()
            # v7->v8 (V2-776 D1): the worker's live state, durable. Same idempotent per-column ALTER as above.
            tcols = {r[1] for r in self.conn.execute("PRAGMA table_info(tasks)").fetchall()}
            for name, stmt in _schema.TASKS_STATUS_COLUMNS:
                if tcols and name not in tcols:
                    self.conn.execute(stmt)
            # v8->v9 (V2-776 M): the row's verdict; v10->v11 (V2-851): what it waits for and how it resumes
            # v12->v13 (INI-078): the orchestrator's owner, priority and position, then the queue's index
            for name, stmt in (*_schema.TASKS_V9_COLUMNS, *_schema.TASKS_V11_COLUMNS, *_schema.TASKS_V13_COLUMNS,
                               *_schema.TASKS_V14_COLUMNS):          # v13->v14 (INI-078 #5): how long it lives
                if tcols and name not in tcols:
                    self.conn.execute(stmt)
            for stmt in _schema.TASKS_V13_INDEXES:
                self.conn.execute(stmt)
            # v5->v6 (V2-242): give background pills their author in the KEY. Runs ONCE, gated on the version.
            if version < 6:
                self._namespace_widget_slots()
            if version < 10:      # a distilled `result` was always a request (refactor2710-11 T-01)
                self.conn.execute("UPDATE memories SET kind='request' WHERE kind='result' "
                                  "AND json_extract(meta,'$.path')='llm'")
            if "errands" in have:   # v14->v15 (INI-078 C7): an errand is a task of the queue; old tables kept `*_v14`
                from . import migrate_errands
                migrate_errands.run(self.conn)
            if version < _schema.SCHEMA_VERSION:
                self.conn.execute(f"PRAGMA user_version={_schema.SCHEMA_VERSION}")
            self.conn.commit()

    def _unhang_entries(self):
        """The `about` edges a piece's entries got before an entry was kept out of the concept graph (INI-084).

        What it deletes is KEPT, in the same transaction, in `edges_v16_about`; a rollback puts it back with
        `INSERT OR IGNORE INTO edges (from_id, to_id, type, weight) SELECT from_id, to_id, type, weight
        FROM edges_v16_about` (`RESTORE_V16`). The table goes when INI-084 step 1 is declared done. The kinds are the
        record kinds written in `sys_kv` (`record.kinds`); without them nothing is deleted, and that is said."""
        row = self.conn.execute("SELECT value FROM sys_kv WHERE key='record.kinds'").fetchone()
        try:
            kinds = sorted(__import__("json").loads(row[0])) if row and row[0] else []
        except ValueError as e:
            kinds = []
            logger.warning(f"memory v16: record.kinds unreadable ({e!r})")
        if not kinds:
            logger.warning("memory v16: no record kinds known yet — no entry's concept edges removed")
            return
        ph = ",".join("?" * len(kinds))
        ids = f"SELECT id FROM memories WHERE kind IN ({ph})"
        where = f"type='about' AND (from_id IN ({ids}) OR to_id IN ({ids}))"
        self.conn.execute("CREATE TABLE IF NOT EXISTS edges_v16_about "
                          "(from_id INTEGER, to_id INTEGER, type TEXT, weight REAL, PRIMARY KEY (from_id, to_id, type))")
        self.conn.execute(f"INSERT OR IGNORE INTO edges_v16_about SELECT from_id, to_id, type, weight FROM edges "
                          f"WHERE {where}", (*kinds, *kinds))
        self.conn.execute(f"DELETE FROM edges WHERE {where}", (*kinds, *kinds))

    def _namespace_widget_slots(self):
        """Rename pills a widget tick wrote so their slot carries the author (`<widget-id>:<key>`).

        Mirror of `widgets/background.py::TickCtx._own_slot`, applied to what is already on disk. Both readers
        that separate «the operator's own facts» from «a background dump» key on the SHAPE of the slot — the
        passive block since the 2026-07-14 audit, the worker dossier since 2026-08-21 — and a tick can no longer
        write an un-namespaced slot (V2-242). Without this the old rows stay in the old shape forever: supersede
        is by EXACT slot, so `weather:soria` is never replaced by `meteo-soria:weather:soria`, and an
        installation that has been running for months keeps a frozen copy competing in recall.

        `meta.widget` was stamped by the OLD writer too, so the author is known for every affected row. Rows
        without it are left alone: an un-namespaced slot with no widget is the operator's own and must not move.
        Collapsing is by (new slot): the NEWEST row wins and the rest are invalidated, which is what supersede
        would have done had the keys matched all along.
        """
        rows = self.conn.execute(
            "SELECT id, slot, json_extract(meta,'$.widget') AS w, updated FROM memories "
            "WHERE valid=1 AND json_extract(meta,'$.widget') IS NOT NULL"
        ).fetchall()
        renamed, collapsed = 0, 0
        winners: dict[str, tuple] = {}
        for r in rows:
            base = str(r["w"] or "").strip() or "widget"
            raw = " ".join(str(r["slot"] or "").split()).strip()
            new = f"{base}:note" if not raw else (raw if raw.startswith(f"{base}:") else f"{base}:{raw}")
            if new != (r["slot"] or ""):
                self.conn.execute("UPDATE memories SET slot=? WHERE id=?", (new, r["id"]))
                renamed += 1
            prev = winners.get(new)
            # Newest wins; `updated` ties break by id (monotonic), same rule the writer's supersede uses.
            if prev is None or (r["updated"] or 0, r["id"]) > (prev[0], prev[1]):
                if prev is not None:
                    self.conn.execute("UPDATE memories SET valid=0 WHERE id=?", (prev[1],))
                    collapsed += 1
                winners[new] = (r["updated"] or 0, r["id"])
            else:
                self.conn.execute("UPDATE memories SET valid=0 WHERE id=?", (r["id"],))
                collapsed += 1
        if renamed or collapsed:
            logger.info(f"memory v5->v6: namespaced {renamed} widget slots, "
                        f"invalidated {collapsed} duplicates of the old key")

    def schema_version(self) -> int:
        with self._lock:
            return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def tables(self) -> set[str]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
            ).fetchall()
        return {r[0] for r in rows}

    # ── serialized access ────────────────────────────────────────────────────────────────────────────────
    @contextmanager
    def cursor(self):
        """Cursor under the lock. Commits on clean exit, rolls back on exception. Refused inside an EXCLUSIVE
        transaction of this thread (`exclusive()`): it is reentrant and commits on exit, so it would commit the outer
        transaction half done — the caller must not reach another store from inside one."""
        if getattr(_EXCLUSIVE, "on", False):
            raise RuntimeError("a store reached from inside an exclusive transaction: it would commit it half done")
        with self._lock:
            cur = self.conn.cursor()
            try:
                yield cur
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            finally:
                cur.close()

    def execute(self, sql: str, params: tuple | list = ()):  # simple write with commit
        with self.cursor() as cur:
            cur.execute(sql, params)
            return cur.lastrowid

    def query(self, sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
        return self._read(sql, params, one=False)

    def query_one(self, sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
        return self._read(sql, params, one=True)

    def close(self):
        with self._lock:
            readers, self._readers = [r for r in self._readers.values() if r is not None], {}
            for conn, in_use in readers:
                try:
                    with in_use:            # never under a read of its thread: sqlite crashes the process there
                        conn.close()
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"memory db: a read-only connection did not close ({e!r})")
            try:
                self.conn.close()
            except Exception:
                pass


# ── module singleton ────────────────────────────────────────────────────────────────────────────────────
_DB: Database | None = None
# RLock, not Lock (2026-08-16): on a fresh DB, Database.__init__ -> _migrate() -> embeddings.dim() ->
# _resolve_backend() -> _ollama_embed() logs perf via voice.observer.perf(), which walks emit() ->
# stamp_identity() -> nucleo.runstate.stopped() -> kv_get() -> get_db() again, on the SAME thread, before
# the first get_db() call has returned. A plain Lock self-deadlocks there every time; RLock does not.
_DB_LOCK = threading.RLock()


_EXCLUSIVE = threading.local()


@contextmanager
def exclusive(db: "Database"):
    """One transaction of its own on the shared connection, under its lock: `BEGIN IMMEDIATE` … `COMMIT`, rolled back
    on any exception (a crash included). While it is open this thread may not enter `cursor()`, nor open another one.
    Yields the raw connection: reads inside go through it, so they see what the transaction wrote."""
    if getattr(_EXCLUSIVE, "on", False):
        raise RuntimeError("a transaction inside a transaction: the inner one would be lost at commit")
    with db._lock:
        db.conn.execute("BEGIN IMMEDIATE")
        _EXCLUSIVE.on = True
        try:
            yield db.conn
            db.conn.execute("COMMIT")
        except BaseException:
            db.conn.execute("ROLLBACK")
            raise
        finally:
            _EXCLUSIVE.on = False


def get_db() -> Database:
    global _DB
    with _DB_LOCK:
        if _DB is None:
            _DB = Database()
        return _DB


def reset_db():
    """Close the singleton (tests / ZAELAR_DB change). The next `get_db()` reopens it."""
    global _DB
    with _DB_LOCK:
        if _DB is not None:
            _DB.close()
            _DB = None
