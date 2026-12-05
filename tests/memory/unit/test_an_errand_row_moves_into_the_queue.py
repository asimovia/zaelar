"""v14 → v15 (INI-078 C7): an errand with a third party is a task of the ONE queue; its old table goes, its data does not.

A database written before v15 holds `errands` rows (with a mirror row in `tasks`, no owner) and `errand_threads`. On
open, every errand becomes its task of the queue (`owner='errand'`, its life `lives_until`, its own state in
`progress["errand"]`), every conversation a `task_threads` row naming it, and only after the counts match are the old
tables RENAMED `*_v14` (kept one release). A mismatch rolls the whole move back and leaves the old tables as they were.
"""
from __future__ import annotations

import json
import sqlite3
import time

import pytest

#: the v14 tables, verbatim (their DDL left the schema in v15)
_V14 = [
    """CREATE TABLE errands (id TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'generic', title TEXT,
       objective TEXT NOT NULL, mandate TEXT, state TEXT NOT NULL DEFAULT 'contacting', unknowns TEXT, done_when TEXT,
       last_inbound TEXT, wake_count INTEGER NOT NULL DEFAULT 0, trace_id TEXT, deadline INTEGER NOT NULL,
       expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, closed_at INTEGER,
       outcome TEXT)""",
    """CREATE TABLE errand_threads (platform TEXT NOT NULL, chat_id TEXT NOT NULL, errand_id TEXT NOT NULL,
       contact_id TEXT, bound_at INTEGER NOT NULL, PRIMARY KEY (platform, chat_id))""",
]
NOW = int(time.time())


def _errand(conn, eid, state, *, closed=None, done_when=None, mirror=True):
    conn.execute("INSERT INTO errands VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (eid, "meeting", f"meet {eid}", f"arrange a meeting ({eid})",
                  json.dumps({"parties": ["c-1"], "may": ["message", "schedule"]}), state, json.dumps(["time"]),
                  json.dumps(done_when or {"at": "2099-01-01 10:00"}), "m-7", 2, f"tr-{eid}", NOW + 3600,
                  NOW + 7200, NOW - 600, NOW - 60, closed, "met" if closed else ""))
    if mirror:   # the board's mirror row v14 kept for it: no owner, kind «encargo»
        conn.execute("INSERT INTO tasks (id, title, goal, kind, state, created_at, progress) VALUES (?,?,?,?,?,?,?)",
                     (f"errand:{eid}", f"meet {eid}", "x", "encargo", "running", NOW - 600,
                      json.dumps({"card": {"heard": "his words"}})))


@pytest.fixture()
def v14(tmp_path, monkeypatch):
    """A v15 file turned back into a real v14 one: the old tables, rows in them, `user_version=14`."""
    path = tmp_path / "zaelar.db"
    monkeypatch.setenv("ZAELAR_DB", str(path))
    import memory.db as _db
    _db.reset_db()
    _db.get_db()                              # the current schema (tasks, task_threads …)
    _db.reset_db()
    conn = sqlite3.connect(path)
    for ddl in _V14:
        conn.execute(ddl)
    _errand(conn, "e1", "negotiating")
    _errand(conn, "e2", "closed", closed=NOW - 30)
    _errand(conn, "e3", "abandoned", closed=NOW - 20, mirror=False)
    conn.execute("INSERT INTO errand_threads VALUES ('telegram','chat-1','e1','c-1',?)", (NOW - 500,))
    conn.execute("INSERT INTO errand_threads VALUES ('whatsapp','chat-2','e2','c-2',?)", (NOW - 400,))
    conn.execute("INSERT INTO sys_kv (key, value) VALUES ('tasks.next_num', '4')")
    conn.execute("PRAGMA user_version=14")
    conn.commit()
    conn.close()
    yield path
    _db.reset_db()


def _tables(path) -> set[str]:
    with sqlite3.connect(path) as c:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_every_errand_becomes_its_task_of_the_queue_and_nothing_is_dropped(v14):
    import memory.db as _db
    from nucleo import errands, queue
    _db.get_db()                                     # the open runs the migration
    tables = _tables(v14)
    assert {"errands_v14", "errand_threads_v14", "task_threads"} <= tables and "errands" not in tables
    with sqlite3.connect(v14) as c:                  # the old rows are still on disk, renamed
        assert c.execute("SELECT COUNT(*) FROM errands_v14").fetchone()[0] == 3
    live = errands.get("errand:e1")
    assert live["state"] == "negotiating" and live["kind"] == "meeting" and live["last_inbound"] == "m-7"
    assert live["mandate"]["may"] == ["message", "schedule"] and live["unknowns"] == ["time"]
    assert live["expires_at"] == NOW + 7200 and live["deadline"] == NOW + 3600 and live["trace_id"] == "tr-e1"
    row = queue._store().task_get("errand:e1")
    assert (row["owner"], row["state"], row["waiting_for"], row["lives_until"]) == ("errand", "waiting", "reply",
                                                                                     NOW + 7200)
    assert row["progress"]["card"] == {"heard": "his words"}, "what the mirror row already carried is kept"
    assert errands.for_thread("telegram", "chat-1")["id"] == "errand:e1"
    assert errands.get("errand:e2")["state"] == "closed" and queue._store().task_get("errand:e2")["state"] == "done"
    assert errands.last_for_thread("whatsapp", "chat-2")["id"] == "errand:e2", "a closed one still remembered"
    assert errands.for_thread("whatsapp", "chat-2") is None, "…and owns nothing"
    assert errands.get("errand:e3")["state"] == "abandoned", "an errand with no mirror row gets its task row"
    nums = sorted(queue._store().task_get(f"errand:{e}")["num"] for e in ("e1", "e2", "e3"))
    assert nums == [4, 5, 6] and errands.live() == [errands.get("errand:e1")]


def test_a_second_open_moves_nothing_again(v14):
    import memory.db as _db
    from nucleo import queue
    _db.get_db()
    before = queue._store().task_get("errand:e1")
    _db.reset_db()
    _db.get_db()
    assert queue._store().task_get("errand:e1") == before


def test_a_count_mismatch_rolls_the_whole_move_back(v14, monkeypatch):
    import memory.db as _db
    from memory import migrate_errands
    real = migrate_errands._fields
    monkeypatch.setattr(migrate_errands, "_fields", lambda r, *a: {**real(r, *a), "owner": "worker"}
                        if r["id"] == "e2" else real(r, *a))
    _db.get_db()
    tables = _tables(v14)
    assert {"errands", "errand_threads"} <= tables and "errands_v14" not in tables, "the old tables stay"
    with sqlite3.connect(v14) as c:
        assert c.execute("SELECT COUNT(*) FROM task_threads").fetchone()[0] == 0
        assert c.execute("SELECT owner FROM tasks WHERE id='errand:e1'").fetchone()[0] in (None, ""), "rolled back"


def test_after_a_downgrade_a_closed_errand_never_comes_back(v14):
    """upgrade → downgrade (v14 code recreates `errands` and writes an errand) → upgrade → close → reopen: the
    recreated table was emptied by the move, so the old row is never written back over the closed task."""
    import memory.db as _db
    from nucleo import errands, queue
    _db.get_db()
    _db.reset_db()
    conn = sqlite3.connect(v14)                       # the downgrade: v14 code recreates its tables and writes
    for ddl in _V14:
        conn.execute(ddl)
    _errand(conn, "e9", "negotiating", mirror=False)
    conn.execute("INSERT INTO errand_threads VALUES ('telegram','chat-9','e9','c-9',?)", (NOW - 100,))
    conn.execute("PRAGMA user_version=14")
    conn.commit()
    conn.close()
    _db.get_db()                                      # the re-upgrade
    assert errands.for_thread("telegram", "chat-9")["id"] == "errand:e9"
    with sqlite3.connect(v14) as c:
        assert c.execute("SELECT COUNT(*) FROM errands").fetchone()[0] == 0, "the recreated table is emptied"
        assert c.execute("SELECT COUNT(*) FROM errands_v14 WHERE id='e9'").fetchone()[0] == 1, "…its rows kept"
    assert errands.close("errand:e9", "closed", why="verified")
    _db.reset_db()
    _db.get_db()                                      # a plain restart
    assert queue._store().task_get("errand:e9")["state"] == "done"
    assert errands.for_thread("telegram", "chat-9") is None, "a released conversation is not given back"
