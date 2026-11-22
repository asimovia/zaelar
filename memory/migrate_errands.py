"""memory/migrate_errands.py — v14 → v15: an errand with a third party becomes a task of the queue (INI-078 C7).

Before v15 an errand had its own table (`errands`) and its conversations theirs (`errand_threads`), with a MIRROR row
in `tasks` (`errand:<id>`, no owner) so the board could show it. From v15 the task row IS the errand: `owner='errand'`,
its life is `lives_until`, its third-party state rides in `progress["errand"]`, and its conversations are
`task_threads` rows naming the task id.

Run once by `db._migrate` while the old table is still there. ONE savepoint: every errand row is upserted onto its task
row and every binding copied; the counts are checked; only then are the old tables RENAMED `errands_v14` /
`errand_threads_v14` (kept for one release, so nothing is lost if a reading was wrong — a later version drops them).
On any mismatch or error the savepoint is rolled back and both old tables stay exactly as they were. Never raises.

A DOWNGRADE (a release rolled back) runs v14 code, which recreates `errands` EMPTY beside the kept `errands_v14`. On
the next upgrade this move finds both: it moves what the new `errands` holds (what the old code wrote meanwhile),
adds those rows to the kept `*_v14` copy and EMPTIES the recreated table — so a later open moves nothing and can never
write an old row back over a task the new code has since closed (or rebind a conversation it released).

This module goes, with the `*_v14` tables, in the release that drops them — and that release also drops `errands`
when it is empty (left by such a downgrade).
"""
from __future__ import annotations

import json
import sqlite3

from loguru import logger

#: an errand's old state → the task's state (an open errand waits for the other side's word)
_STATE = {"gathering": "waiting", "contacting": "waiting", "negotiating": "waiting", "agreed": "waiting",
          "closed": "done", "abandoned": "cancelled", "blocked": "failed"}
KEY = "errand"
OLD, OLD_THREADS = "errands", "errand_threads"


def _json(raw, empty):
    try:
        return json.loads(raw) if raw else empty
    except Exception:  # noqa: BLE001 — an unreadable column costs that field, never the errand
        return empty


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}


def task_id(errand_id) -> str:
    """The task id of an old errand id — the id its mirror row already had."""
    eid = str(errand_id or "")
    return eid if eid.startswith("errand:") else f"errand:{eid}"


def run(conn: sqlite3.Connection) -> dict:
    """Move every old errand into the queue. Returns {errands, threads, renamed} (or {skipped|failed: why})."""
    have = _tables(conn)
    if OLD not in have:
        return {"skipped": "no errands table"}
    conn.execute("SAVEPOINT errands_v15")
    try:
        out = _move(conn, have)
        conn.execute("RELEASE errands_v15")
        logger.info(f"memory: errands moved into the queue — {out}")
        return out
    except Exception as e:  # noqa: BLE001 — a migration that failed leaves the old tables exactly as they were
        conn.execute("ROLLBACK TO errands_v15")
        conn.execute("RELEASE errands_v15")
        logger.warning(f"memory: errands NOT moved into the queue, old tables kept ({e!r})")
        return {"failed": repr(e)[:200]}


def _fields(r: dict, progress: dict, num: int, pos: float) -> dict:
    """The task row of one old errand row (the field mapping of the design note)."""
    state = _STATE.get(str(r.get("state") or ""), "waiting")
    live = state == "waiting"
    return {
        "title": str(r.get("title") or r.get("objective") or "")[:200], "goal": str(r.get("objective") or ""),
        "kind": "encargo", "mode": "now", "state": state, "visible": 1, "origin": "voz", "surface": "voz",
        "trace_id": str(r.get("trace_id") or ""), "outcome": str(r.get("outcome") or "")[:600],
        "created_at": int(r.get("created_at") or 0), "started_at": int(r.get("created_at") or 0) or None,
        "finished_at": None if live else (int(r.get("closed_at") or 0) or int(r.get("updated_at") or 0) or None),
        "playbook": str(r.get("kind") or "generic"), "owner": "errand", "priority": 0, "position": pos, "num": num,
        "lives_until": int(r.get("expires_at") or 0) or None,
        "waiting_for": "reply" if live else "", "waiting_since": int(r.get("updated_at") or 0) if live else None,
        "progress": json.dumps(progress, ensure_ascii=False),
    }


def _move(conn: sqlite3.Connection, have: set[str]) -> dict:
    cols = [d[1] for d in conn.execute(f"PRAGMA table_info({OLD})").fetchall()]
    rows = [dict(zip(cols, r)) for r in conn.execute(f"SELECT * FROM {OLD} ORDER BY created_at ASC").fetchall()]
    kept = conn.execute("SELECT value FROM sys_kv WHERE key='tasks.next_num'").fetchone()
    top = conn.execute("SELECT COALESCE(MAX(num), 0) FROM tasks").fetchone()[0]
    num = max(int(json.loads(kept[0])) if kept else 1, int(top or 0) + 1)
    pos = float(conn.execute("SELECT COALESCE(MAX(position), 0) FROM tasks WHERE owner='errand'").fetchone()[0] or 0)
    for r in rows:
        tid = task_id(r["id"])
        payload = {"state": str(r.get("state") or "contacting"), "mandate": _json(r.get("mandate"), {}),
                   "unknowns": _json(r.get("unknowns"), []), "done_when": _json(r.get("done_when"), {}),
                   "last_inbound": str(r.get("last_inbound") or ""), "wake_count": int(r.get("wake_count") or 0),
                   "deadline": int(r.get("deadline") or 0)}
        before = conn.execute("SELECT progress, num FROM tasks WHERE id=?", (tid,)).fetchone()
        progress = {**_json(before[0] if before else "", {}), KEY: payload}
        if before and before[1]:
            this = int(before[1])
        else:
            this, num = num, num + 1
        pos += 1.0
        f = _fields(r, progress, this, pos)
        if before:
            conn.execute(f"UPDATE tasks SET {', '.join(f'{k}=?' for k in f)} WHERE id=?", (*f.values(), tid))
        else:
            conn.execute(f"INSERT INTO tasks (id, {', '.join(f)}) VALUES (?, {', '.join('?' for _ in f)})",
                         (tid, *f.values()))
    conn.execute("INSERT INTO sys_kv (key, value) VALUES ('tasks.next_num', ?) ON CONFLICT(key) DO UPDATE SET "
                 "value=excluded.value", (json.dumps(num),))
    threads = bound = 0
    if OLD_THREADS in have:
        old = conn.execute(f"SELECT platform, chat_id, errand_id, contact_id, bound_at FROM {OLD_THREADS}").fetchall()
        threads = len(old)
        for t in old:
            conn.execute("INSERT OR IGNORE INTO task_threads (platform, chat_id, task_id, contact_id, bound_at) "
                         "VALUES (?,?,?,?,?)", (t[0], t[1], task_id(t[2]), t[3], t[4]))
        bound = sum(1 for t in old if conn.execute(
            "SELECT 1 FROM task_threads WHERE platform=? AND chat_id=? AND task_id=?",
            (t[0], t[1], task_id(t[2]))).fetchone())
    # the check: every errand is its task of the queue, and every conversation still names it
    moved = sum(1 for r in rows if conn.execute("SELECT 1 FROM tasks WHERE id=? AND owner='errand'",
                                                (task_id(r["id"]),)).fetchone())
    if moved != len(rows) or bound != threads:
        raise RuntimeError(f"count mismatch: {moved}/{len(rows)} errands, {bound}/{threads} conversations")
    renamed = []
    for name in (OLD, OLD_THREADS):
        if name not in have:
            continue
        if f"{name}_v14" in have:   # recreated by a downgrade: its rows join the kept copy, and it is EMPTIED
            conn.execute(f"INSERT OR REPLACE INTO {name}_v14 SELECT * FROM {name}")
            conn.execute(f"DELETE FROM {name}")
        else:
            conn.execute(f"ALTER TABLE {name} RENAME TO {name}_v14")
            renamed.append(name)
    conn.execute("DROP INDEX IF EXISTS idx_errands_state")
    conn.execute("DROP INDEX IF EXISTS idx_errand_threads_errand")
    return {"errands": len(rows), "threads": threads, "renamed": renamed}
