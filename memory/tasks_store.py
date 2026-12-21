"""Durable task rows and artifacts. The caller owns lifecycle rules. Frequent worker progress stays in RAM."""
from __future__ import annotations

from contextlib import contextmanager
import json
import re
import time

from loguru import logger

from . import db as _db_mod

#: States a task is still ALIVE in — what the «En curso» sub-tab and the rail counter read.
LIVE_STATES = ("pending", "running", "waiting")
#: …and the ones it is over in. `cancelled` is kept apart from `failed` deliberately: the operator stopping
#: something is not the same event as it breaking, and a list that conflates them cannot be read.
DONE_STATES = ("done", "failed", "cancelled")
_KEEP_ENDED = "CASE WHEN tasks.state IN %s THEN tasks.{0} ELSE excluded.{0} END" % (DONE_STATES,)
INLINE_RETENTION_S = 48 * 3600          # V2-776 M1 — see `tasks_prune`

_COLUMNS = ("id", "title", "goal", "kind", "mode", "state", "visible", "origin", "schedule", "surface",
            "sheet", "trace_id", "parent_id", "outcome", "created_at", "started_at", "due_at", "finished_at",
            # V2-776 D1 — the worker's live state (see the v7→v8 note in `memory/schema/`)
            "phase", "progress", "heartbeat_at", "reported_at", "error_class", "attempts",
            # V2-776 M — the circuit's verdict on how the request ended (see the v8→v9 note in `memory/schema/`)
            "verdict",
            # V2-851 F1a — what the task waits for and how it is resumed (see the v10→v11 note in `memory/schema/`)
            "session_id", "cwd", "waiting_for", "waiting_since", "deadline", "ask_id", "ask", "playbook",
            # INI-078 — the orchestrator's queue: who runs it, how urgent, its order (see the v12→v13 note)
            "owner", "priority", "position", "num",
            # INI-078 #5 — how long an open task lives (see the v13→v14 note)
            "lives_until")


def _row(r) -> dict:
    """One DB row → a plain dict, with `schedule` parsed back into an object."""
    d = dict(r)
    raw = d.get("schedule")
    if raw:
        try:
            d["schedule"] = json.loads(raw)
        except Exception:  # noqa: BLE001 — a corrupt blob is not worth losing the row over
            d["schedule"] = {}
    else:
        d["schedule"] = {}
    d["visible"] = bool(d.get("visible", 1))
    try:
        d["progress"] = json.loads(d["progress"]) if d.get("progress") else {}
    except Exception:  # noqa: BLE001 — same as `schedule`: a corrupt blob does not cost the row
        d["progress"] = {}
    return d


# ── write ────────────────────────────────────────────────────────────────────────────────────────────────
def task_put(row: dict, *, if_absent: bool = False) -> None:
    """Upsert and reindex a task, preserving any terminal state across redispatch."""
    now = int(time.time())
    tid = str(row.get("id") or "").strip()
    if not tid:
        return
    sch = row.get("schedule") or {}
    try:
        _db_mod.get_db().execute(
            "INSERT INTO tasks (id, title, goal, kind, mode, state, visible, origin, schedule, surface, "
            "sheet, trace_id, parent_id, outcome, created_at, started_at, due_at, finished_at, waiting_for, waiting_since, progress) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            + ("ON CONFLICT(id) DO NOTHING" if if_absent else   # a birth never overwrites a row that moved on
               "ON CONFLICT(id) DO UPDATE SET title=excluded.title, goal=excluded.goal, kind=excluded.kind, "
               # an ENDED row is not rewound by an upsert (a mirror re-written each beat): its ending has one writer,
               # `circuit.settle` (V2-851 §3b), and a relaunch moves it explicitly with `task_patch`
               f"mode=excluded.mode, state={_KEEP_ENDED.format('state')}, visible=excluded.visible, "
               "origin=excluded.origin, "
               "schedule=excluded.schedule, surface=excluded.surface, sheet=excluded.sheet, "
               "parent_id=excluded.parent_id, outcome=excluded.outcome, started_at=excluded.started_at, "
               # a later writer that does not know the turn's trace never blanks the one the birth wrote (V2-851)
               "trace_id=COALESCE(NULLIF(excluded.trace_id, ''), tasks.trace_id), "
               f"due_at=excluded.due_at, finished_at={_KEEP_ENDED.format('finished_at')} "
               # a task of the queue has ONE writer, the queue (`nucleo/queue`): no upsert rewrites it
               "WHERE tasks.owner IS NULL OR tasks.owner=''"),
            (tid, str(row.get("title") or ""), str(row.get("goal") or ""),
             str(row.get("kind") or "generic"), str(row.get("mode") or "now"),
             str(row.get("state") or "pending"), 1 if row.get("visible", True) else 0,
             str(row.get("origin") or "voz"),
             json.dumps(sch, ensure_ascii=False) if sch else "",
             str(row.get("surface") or ""), str(row.get("sheet") or ""),
             str(row.get("trace_id") or ""), str(row.get("parent_id") or ""),
             str(row.get("outcome") or ""), int(row.get("created_at") or now),
             int(row.get("started_at") or 0) or None,
             int(row.get("due_at") or 0) or None,
             int(row.get("finished_at") or 0) or None, str(row.get("waiting_for") or ""), row.get("waiting_since"),
             json.dumps(row["progress"], ensure_ascii=False) if row.get("progress") else ""))
    except Exception:  # noqa: BLE001
        return
    _reindex(tid, str(row.get("title") or ""), str(row.get("goal") or ""))


def task_patch(task_id: str, **fields) -> bool | None:
    """Change a few columns of an existing task. Unknown column names are ignored, never interpolated. A task of the
    queue (a row with an `owner`) is never changed here: its one writer is the queue (`queue_patch`, INI-078 Q-4)."""
    return _patch(task_id, fields, queued=False)


def task_claim(task_id: str, frm: str, to: str, *, waiting_for: str = "", clock: tuple[str, str] | None = None) -> bool:
    """Claim once. A clock guards the wait and its job without clearing the recurring wait marker."""
    try:
        with _db_mod.get_db().cursor() as cur:
            clear = ", waiting_for='', waiting_since=NULL" if waiting_for else ""
            guard = " AND waiting_for=? AND COALESCE(CAST(json_extract(schedule, '$.job') AS TEXT),'')=?" if clock else ""
            cur.execute(f"UPDATE tasks SET state=?{clear} WHERE id=? AND state=? AND (owner IS NULL OR owner='') "
                        "AND (?='' OR waiting_for=?)" + guard,
                        (str(to), str(task_id or ""), str(frm), waiting_for, waiting_for, *(clock or ())))
            return cur.rowcount == 1
    except Exception as e:  # noqa: BLE001 — not claimed: the caller does not run (never twice is the safe side)
        logger.warning(f"tasks_store: claim of {task_id} {frm}→{to} failed: {e!r}")
        return False


def queue_patch(task_id: str, **fields) -> bool | None:
    """Change a few columns of a task of the queue — the queue's own door (`nucleo/queue`), and only its."""
    return _patch(task_id, fields, queued=True)


def _patch(task_id: str, fields: dict, *, queued: bool) -> bool | None:
    tid = str(task_id or "").strip()
    receipt = fields.pop("_receipt", None)
    expiry = fields.pop("_expiry", None)
    swap = fields.pop("_artifact", None)
    opening = fields.pop("_opening", None)
    sets, args = [], []
    for k, v in fields.items():
        if k not in _COLUMNS or k == "id":
            continue
        if k in ("schedule", "progress"):
            v = json.dumps(v or {}, ensure_ascii=False) if v else ""
        elif k == "visible":
            v = 1 if v else 0
        sets.append(f"{k}=?")
        args.append(v)
    if not tid or not sets:
        return
    try:
        with _db_mod.get_db().cursor() as cur:
            guard, values = "", []
            if expiry:
                prior, slot, generation, revision = expiry
                guard = (" AND state='waiting' AND waiting_for='user_answer' AND ask_id IS ? AND waiting_since IS ?"
                         " AND deadline IS ? AND lives_until IS ? AND (SELECT json_extract(payload,'$.gen')"
                         " FROM task_artifacts WHERE task_id=tasks.id AND slot=?) IS ? AND (SELECT json_extract(payload,'$.rev')"
                         " FROM task_artifacts WHERE task_id=tasks.id AND slot=?) IS ?")
                values.extend((prior.get("ask_id"), prior["waiting_since"], prior.get("deadline"), prior.get("lives_until"),
                               slot, generation, slot, revision))
            if receipt:
                slot, ask_id, gen, rev = receipt
                if ask_id:
                    guard += " AND state='waiting' AND waiting_for='user_answer' AND ask_id=?"
                    values.append(ask_id)
                guard += (" AND EXISTS (SELECT 1 FROM task_artifacts WHERE task_id=tasks.id AND slot=? "
                          "AND json_extract(payload,'$.gen')=? AND json_extract(payload,'$.rev')=?)")
                values.extend((slot, gen, rev))
            if opening:
                prior, slot, entry, expect, archive, checkpoint = opening
                guard += " AND state=? AND owner IS ? AND ask_id IS ? AND waiting_for IS ?"
                values.extend(prior.get(k) for k in ("state", "owner", "ask_id", "waiting_for"))
                if checkpoint:
                    guard += " AND session_id=? AND COALESCE(playbook,'')=? AND COALESCE(cwd,'')=?"
                    values.extend(checkpoint[1][k] for k in ("session", "playbook", "cwd"))
            if swap and queued:
                slot, previous, replacement, row = swap
                guard += " AND state=? AND owner=? AND waiting_for IS ? AND ask_id IS ? AND session_id IS ?"
                values.extend(row.get(k) for k in ("state", "owner", "waiting_for", "ask_id", "session_id"))
            elif swap:
                slot, previous, replacement, row = swap
                guard += " AND state=? AND schedule=? AND lives_until IS ? AND due_at IS ? AND mode=? AND title IS ? AND waiting_for IS ?"
                values.extend((row["state"], json.dumps(row["schedule"], ensure_ascii=False), row.get("lives_until"),
                               row.get("due_at"), row["mode"], row.get("title"), row.get("waiting_for")))
            cur.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=? AND "
                        + ("owner IS NOT NULL AND owner<>''" if queued else "(owner IS NULL OR owner='')") + guard,
                        (*args, tid, *values))
            changed = cur.rowcount
            if opening:
                if not changed:
                    return False
                if not _move_artifact(cur, tid, slot, json.dumps(entry, ensure_ascii=False), int(time.time()), expect, None, archive):
                    raise ValueError("question changed during wait")
                if checkpoint:
                    _put_artifact(cur, tid, *checkpoint, int(time.time()))
                return True
            if swap and changed:
                # A stale payload rolls the row back in the same transaction.
                cur.execute("UPDATE task_artifacts SET payload=?, created_at=? WHERE task_id=? AND slot=? AND payload=?",
                            (json.dumps(replacement, ensure_ascii=False), int(time.time()), tid, slot,
                             json.dumps(previous, ensure_ascii=False)))
                if cur.rowcount != 1:
                    raise ValueError("artifact changed")
            if receipt or expiry:
                return changed == 1
    except Exception:  # noqa: BLE001
        return
    if not changed and not queued and (task_get(tid) or {}).get("owner"):
        _refused(tid, sorted(k for k in fields if k in _COLUMNS))
        return
    if "title" in fields or "goal" in fields:
        cur = task_get(tid) or {}
        _reindex(tid, str(cur.get("title") or ""), str(cur.get("goal") or ""))
    if swap or queued:
        return changed == 1


def _refused(task_id: str, fields: list) -> None:
    """A generic write reached a task of the queue, whose one writer is the queue: refused — and SAID, naming the
    writer, so a writer that never became a signal is found instead of dropping its change in silence."""
    import inspect
    import bus
    where = next((f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.function}" for f in inspect.stack()[2:5]
                  if not f.filename.endswith("tasks_store.py")), "?")
    logger.warning(f"tasks_store: a generic write to the queue's task {task_id} refused ({fields}) from {where}")
    try:
        bus.emit_sync("queue.refused", {"task_id": task_id, "fields": fields, "writer": where,
                                        "why": "a generic write to a task of the queue"})
    except Exception as e:  # noqa: BLE001 — the warning above already names it
        logger.debug(f"tasks_store: the refusal not published ({e!r})")


def _reindex(task_id: str, title: str, goal: str) -> None:
    """Keep `fts_tasks` in step with one row. Delete-then-insert because FTS5 has no upsert.

    Missing FTS5 is survivable — the candidate search degrades to a LIKE scan in `task_search`, which is
    slower and blunter but never absent. A store that raised here would lose the task itself over its index.
    """
    try:
        db = _db_mod.get_db()
        db.execute("DELETE FROM fts_tasks WHERE task_id=?", (task_id,))
        db.execute("INSERT INTO fts_tasks (task_id, title, goal) VALUES (?,?,?)", (task_id, title, goal))
    except Exception:  # noqa: BLE001
        pass


def task_forget(task_id: str) -> None:
    """Drop a task and everything hanging off it. Used by the reset paths and by the tests, not by the product:
    a finished task is history, and history is not tidied away behind the operator's back."""
    tid = str(task_id or "").strip()
    if not tid:
        return
    try:
        db = _db_mod.get_db()
        db.execute("DELETE FROM task_artifacts WHERE task_id=?", (tid,))
        db.execute("DELETE FROM task_threads WHERE task_id=?", (tid,))
        db.execute("DELETE FROM fts_tasks WHERE task_id=?", (tid,))
        db.execute("DELETE FROM tasks WHERE id=?", (tid,))
    except Exception:  # noqa: BLE001
        pass


def tasks_clear(states: tuple = DONE_STATES, modes: tuple = ("now",)) -> int:
    """Drop whole task rows (and everything hanging off them). Returns how many went.

    This is the RESET's door and nothing else's. `modes=("now",)` is not a detail: a `scheduled` or
    `recurring` row is a standing commitment of the operator's — «avísame cada lunes» — and a reset of the
    work in progress has never meant «forget what I asked you to remember»: such a row IS the reminder, and its clock
    is derived from it (INI-090 S1 F4).
    """
    if not states:
        return 0
    where = ["state IN (%s)" % ",".join("?" for _ in states)]
    args: list = list(states)
    if modes:
        where.append("mode IN (%s)" % ",".join("?" for _ in modes))
        args.extend(modes)
    cond = " AND ".join(where)
    try:
        db = _db_mod.get_db()
        rows = db.query(f"SELECT id FROM tasks WHERE {cond}", tuple(args))
        ids = [r["id"] for r in rows]
        for tid in ids:
            task_forget(tid)
        return len(ids)
    except Exception:  # noqa: BLE001
        return 0


def tasks_prune(max_age_days: float = 30.0, now: float | None = None) -> int:
    """Sleep-time hygiene: forget FINISHED work older than `max_age_days`. Returns how many went.

    The ledger this replaces had to prune at seven days because it was a 50-entry JSON blob re-serialised on
    every write. A table has neither problem, so the window is a month and the reason for having one at all
    is different: `task_artifacts` holds whole reports, and a year of them is real disk. What is pruned is
    the ROW and its artifacts; the memory pill written when the task closed is not touched here — that one
    ages by the memory's own decay, which is the mechanism for deciding what is still worth knowing.

    Nothing LIVE is ever pruned, whatever its age. A task still running after a month is a task that needs
    looking at, not one that needs deleting.
    """
    now = time.time() if now is None else now
    cutoff = int(now - max(0.0, float(max_age_days)) * 86400.0)
    try:
        db = _db_mod.get_db()
        rows = db.query(
            "SELECT id FROM tasks WHERE state IN (%s) AND COALESCE(finished_at, created_at) < ?"
            % ",".join("?" for _ in DONE_STATES), (*DONE_STATES, cutoff))
        ids = [r["id"] for r in rows]
        # V2-776 M1 — an inline request (an agenda add, a picture search) is worth two days, not a month: it is
        # the recent state the prompt reads, and its lasting part is already in memory and in the widget.
        ids += [r["id"] for r in db.query(
            "SELECT id FROM tasks WHERE kind='inline' AND state IN (%s) AND COALESCE(finished_at, created_at) < ?"
            % ",".join("?" for _ in DONE_STATES), (*DONE_STATES, int(now - INLINE_RETENTION_S)))
            if r["id"] not in ids]
        for tid in ids:
            task_forget(tid)
        return len(ids)
    except Exception:  # noqa: BLE001
        return 0


# ── the queue (INI-078): rows with an `owner`, written only by `nucleo/queue` ─────────────────────────────
#: the counter of task numbers in `sys_kv`: the next `num` an install gives, never one it gave before — a factory reset
#: that clears `sys_kv` (and the tasks with it) starts again at 1
NEXT_NUM = "tasks.next_num"


def queue_insert(row: dict) -> int:
    """Write one NEW task of the queue and give it the install's next number, in ONE transaction. A row of that id with
    no owner yet (born before it was a task) is adopted; one already in the queue is left as it is. Returns its `num`;
    0 when nothing was written."""
    tid = str(row.get("id") or "").strip()
    if not tid:
        return 0
    cols = [c for c in _COLUMNS if c in row and c not in ("schedule", "num")] + ["num"]
    row = {**row, **({"visible": 1 if row["visible"] else 0} if "visible" in row else {}),
           **({"progress": json.dumps(row["progress"] or {}, ensure_ascii=False)} if "progress" in row else {})}
    try:
        with _db_mod.exclusive(_db_mod.get_db()) as conn:
            had = conn.execute("SELECT owner, num FROM tasks WHERE id=?", (tid,)).fetchone()
            if had and had[0]:
                return 0                      # already a task of the queue
            num = int(had[1] or 0) if had else 0
            num = num or _mint(conn)          # a row born with its number keeps it: the one his receipt said
            if had:                           # a row born before it was a task (an errand's turn): the queue adopts it
                sets = [c for c in cols[:-1] if c not in ("id", "created_at")]
                conn.execute(f"UPDATE tasks SET {', '.join(f'{c}=?' for c in sets)}, num=? WHERE id=?",
                             (*(row[c] for c in sets), num, tid))
            else:
                conn.execute(f"INSERT INTO tasks ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                             (*(row[c] for c in cols[:-1]), num))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"tasks_store: queue row {tid} not written ({e!r})")
        return 0
    _reindex(tid, str(row.get("title") or ""), str(row.get("goal") or ""))
    return num


def _mint(conn) -> int:
    """The install's next task number, taken inside the caller's transaction: never one it gave before."""
    kept = conn.execute("SELECT value FROM sys_kv WHERE key=?", (NEXT_NUM,)).fetchone()
    top = conn.execute("SELECT COALESCE(MAX(num), 0) FROM tasks").fetchone()[0]
    num = max(int(json.loads(kept[0])) if kept else 1, int(top or 0) + 1)
    conn.execute("INSERT INTO sys_kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (NEXT_NUM, json.dumps(num + 1)))
    return num


def numbered_at_birth(tid: str) -> int:
    """The number of a row born in the turn (an errand of his), given ONCE when it is born so the turn that started it
    says the number every list later shows (`queue_insert` keeps it when the queue adopts the row). 0 when unwritten."""
    try:
        with _db_mod.exclusive(_db_mod.get_db()) as conn:
            had = conn.execute("SELECT num FROM tasks WHERE id=?", (str(tid),)).fetchone()
            if had is None or had[0]:
                return int(had[0]) if had else 0
            num = _mint(conn)
            conn.execute("UPDATE tasks SET num=? WHERE id=?", (num, str(tid)))
            return num
    except Exception as e:  # noqa: BLE001 — the queue still numbers it when it adopts the row
        logger.debug(f"tasks_store: row {tid} not numbered at birth ({e!r})")
        return 0


def queue_archive(task_id: str, state: str, outcome: str = "", *, expiry=None) -> bool:
    """Archive through the queue writer. A superseded wait cannot archive the new generation."""
    if state not in DONE_STATES:
        return False
    return bool(queue_patch(task_id, state=state, outcome=str(outcome or ""), finished_at=int(time.time()), _expiry=expiry))


def queue_rows(owner: str = "") -> list[dict]:
    """The queue in its order: every row with an owner (or that owner's), by lane, priority and position."""
    where, args = ("owner=?", (owner,)) if owner else ("owner IS NOT NULL AND owner<>''", ())
    try:
        rows = _db_mod.get_db().query(
            f"SELECT * FROM tasks WHERE {where} ORDER BY owner, priority DESC, position ASC, created_at ASC", args)
        return [_row(r) for r in rows]
    except Exception as e:  # noqa: BLE001
        logger.debug(f"tasks_store: the queue unread ({e!r})")
        return []


# ── the conversations a task owns (an errand with a third party, `nucleo/errands`) ─────────────────────────
def _thread_platform(platform, account):
    """Namespace a connector's chat ids by its account. Legacy bindings keep their unqualified key."""
    return f"{platform}|{account}" if account else str(platform)


def thread_bind(platform: str, chat_id, task_id: str, contact_id: str = "", *, replace: bool = False, account="") -> bool:
    """Give this conversation to this task. False when another task already holds it and `replace` is not asked: the
    primary key is what makes «one task per conversation» structural. The caller decides who may be displaced."""
    try:
        _db_mod.get_db().execute(
            f"INSERT {'OR REPLACE ' if replace else ''}INTO task_threads (platform, chat_id, task_id, contact_id, "
            "bound_at) VALUES (?,?,?,?,?)",
            (_thread_platform(platform, account), str(chat_id), str(task_id), str(contact_id or ""), int(time.time())))
        return True
    except Exception as e:  # noqa: BLE001 — the primary key refused it (held by another task), or the store
        logger.debug(f"tasks_store: {platform}:{chat_id} not given to {task_id} ({type(e).__name__})")
        return False


def thread_task(platform: str, chat_id, *, strict=False, account="") -> dict | None:
    """The task this conversation belongs to, whatever its state, or None. ONE indexed lookup (it runs per message)."""
    try:
        rows = _db_mod.get_db().query(
            "SELECT t.* FROM task_threads b JOIN tasks t ON t.id = b.task_id WHERE b.platform=? AND b.chat_id=?",
            (_thread_platform(platform, account), str(chat_id)))
        return _row(rows[0]) if rows else None
    except Exception as e:  # noqa: BLE001
        if strict:
            raise
        logger.debug(f"tasks_store: the task of {platform}:{chat_id} unread ({e!r})")
        return None


def threads_of(task_id: str) -> list[dict]:
    try:
        rows = _db_mod.get_db().query(
            "SELECT platform, chat_id, contact_id, bound_at FROM task_threads WHERE task_id=?", (str(task_id),))
        result = [dict(r) for r in rows]
        for item in result:
            if "|" in item["platform"]:
                item["platform"], item["account"] = item["platform"].split("|", 1)
        return result
    except Exception as e:  # noqa: BLE001
        logger.debug(f"tasks_store: the conversations of {task_id} unread ({e!r})")
        return []


def thread_unbind(task_id: str = "") -> None:
    """Release this task's conversations (or every conversation: the tests, and a factory reset)."""
    try:
        if task_id:
            _db_mod.get_db().execute("DELETE FROM task_threads WHERE task_id=?", (str(task_id),))
        else:
            _db_mod.get_db().execute("DELETE FROM task_threads")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"tasks_store: the conversations of {task_id or 'every task'} not released ({e!r})")


# ── read ─────────────────────────────────────────────────────────────────────────────────────────────────
def task_by_num(num) -> dict | None:
    """The task of the queue whose number is `num` — a number names its row for good, open or ended."""
    try:
        rows = _db_mod.get_db().query("SELECT * FROM tasks WHERE num=?", (int(num),)) if str(num).isdigit() else []
        return _row(rows[0]) if rows else None
    except Exception as e:  # noqa: BLE001 — unreadable: no such task, said
        logger.debug(f"tasks_store: task #{num} unread ({e!r})")
        return None


def task_get(task_id: str, *, strict=False) -> dict | None:
    try:
        rows = _db_mod.get_db().query("SELECT * FROM tasks WHERE id=?", (str(task_id),))
        return _row(rows[0]) if rows else None
    except Exception:  # noqa: BLE001
        if strict:
            raise
        return None


def tasks_where(states: tuple = LIVE_STATES, *, modes: tuple = (), visible_only: bool = True,
                limit: int = 100, newest_first: bool = False, exclude_kinds: tuple = (),
                since: float | None = None, waiting_for: str = "", strict=False, ask_id: str = "") -> list[dict]:
    """Tasks matching a state (and optionally a mode). The defaults are what the «En curso» sub-tab asks for.

    `visible_only` is the admission gate the operator chose: the list shows HIS commissions, and the internal
    ones (memory maintenance, dev, relays) only when the `⚙ todo` switch asks for them.
    """
    if not states:
        return []
    where = ["state IN (%s)" % ",".join("?" for _ in states)]
    args: list = list(states)
    if modes:
        where.append("mode IN (%s)" % ",".join("?" for _ in modes))
        args.extend(modes)
    if visible_only:
        where.append("visible=1")
    if exclude_kinds:
        where.append("kind NOT IN (%s)" % ",".join("?" for _ in exclude_kinds))
        args.extend(exclude_kinds)
    if ask_id:
        where.append("ask_id=?")
        args.append(ask_id)
    if waiting_for:                    # what a waiting row waits on, in the query: a LIMIT never hides one kind behind another
        where.append("waiting_for=?")
        args.append(str(waiting_for))
    if since is not None:
        where.append("COALESCE(finished_at, started_at, created_at) >= ?")
        args.append(int(since))
    order = "COALESCE(finished_at, created_at) DESC" if newest_first else "created_at ASC"
    try:
        rows = _db_mod.get_db().query(
            f"SELECT * FROM tasks WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?",
            (*args, int(limit)))
        return [_row(r) for r in rows]
    except Exception:  # noqa: BLE001
        if strict:
            raise
        return []


def tasks_children(parent_id: str) -> list[dict]:
    """The rows whose `parent_id` is this one, in id order — the steps of a list (V2-771)."""
    try:
        rows = _db_mod.get_db().query("SELECT * FROM tasks WHERE parent_id=? ORDER BY id ASC", (str(parent_id),))
        return [_row(r) for r in rows]
    except Exception:  # noqa: BLE001
        return []


def tasks_of_kind(kind: str, states: tuple = LIVE_STATES) -> list[dict]:
    """Every row of one kind in these states, visible or not — what a boot-time resume needs (V2-771)."""
    if not states:
        return []
    try:
        rows = _db_mod.get_db().query(
            "SELECT * FROM tasks WHERE kind=? AND state IN (%s) ORDER BY created_at ASC"
            % ",".join("?" for _ in states), (str(kind), *states))
        return [_row(r) for r in rows]
    except Exception:  # noqa: BLE001
        return []


def task_search(query: str, limit: int = 5) -> list[dict]:
    """Candidate tasks for a fuzzy reference («the flat-hunting task I told you about»), NEWEST FIRST.

    LEXICAL ONLY, and that is the requirement, not a shortcut: the operator's rule is that the
    candidate search costs no model — an index narrows to ≤5 and a model only CHOOSES among those. The
    chooser is `nucleo/jev.py::select_many`; it is not called from here, because storage does not decide.

    Falls back to LIKE when FTS5 is unavailable or the query has no usable token: blunter, still an answer.
    """
    q = (query or "").strip()
    if not q:
        return []
    ids: list[str] = []
    try:
        # One MATCH over the words that survive tokenising. `OR` rather than the default AND: a reference is
        # a paraphrase, not a quotation, and requiring every word finds nothing far more often than it
        # should. Ranking, not filtering, is what narrows it — that is what bm25 is for.
        words = [w for w in "".join(c if c.isalnum() or c.isspace() else " " for c in q).split() if len(w) > 2]
        if words:
            expr = " OR ".join(words)
            rows = _db_mod.get_db().query(
                "SELECT task_id FROM fts_tasks WHERE fts_tasks MATCH ? ORDER BY bm25(fts_tasks) LIMIT ?",
                (expr, int(limit) * 3))
            ids = [r["task_id"] for r in rows]
    except Exception:  # noqa: BLE001
        ids = []
    if not ids:
        try:
            rows = _db_mod.get_db().query(
                "SELECT id FROM tasks WHERE visible=1 AND (title LIKE ? OR goal LIKE ?) "
                "ORDER BY created_at DESC LIMIT ?", (f"%{q}%", f"%{q}%", int(limit)))
            ids = [r["id"] for r in rows]
        except Exception:  # noqa: BLE001
            return []
    out = []
    for tid in ids:
        row = task_get(tid)
        # Only the operator's own commissions are offered back to him: an internal relay is not something he
        # can have «told us about before».
        if row and row.get("visible"):
            out.append(row)
    out.sort(key=lambda r: -(r.get("created_at") or 0))
    return out[:int(limit)]


# ── artifacts ────────────────────────────────────────────────────────────────────────────────────────────
@contextmanager
def artifact_edit(task_id: str, *slots: str):
    """Edit related artifacts against the locked task. Propagate failures, and never yield across I/O."""
    with _db_mod.exclusive(_db_mod.get_db()) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        old = {}
        for slot in slots:
            raw = conn.execute("SELECT payload FROM task_artifacts WHERE task_id=? AND slot=?", (task_id, slot)).fetchone()
            old[slot] = raw[0] if raw else None
        values = {slot: json.loads(body) for slot, body in old.items() if body is not None}
        yield _row(row) if row else {}, values
        for slot, value in values.items():
            body = json.dumps(value, ensure_ascii=False)
            if old[slot] != body:
                conn.execute("INSERT INTO task_artifacts (task_id, slot, payload, created_at) VALUES (?,?,?,?) "
                             "ON CONFLICT(task_id, slot) DO UPDATE SET payload=excluded.payload, created_at=excluded.created_at",
                             (task_id, slot, body, int(time.time())))


def artifact_put(task_id: str, slot: str, payload) -> None:
    """Store one part of a task's result. Replaces that slot; the others are untouched."""
    tid, sl = str(task_id or "").strip(), str(slot or "").strip()
    if not tid or not sl:
        return
    try:
        _db_mod.get_db().execute(
            "INSERT INTO task_artifacts (task_id, slot, payload, created_at) VALUES (?,?,?,?) "
            "ON CONFLICT(task_id, slot) DO UPDATE SET payload=excluded.payload, "
            "created_at=excluded.created_at",
            (tid, sl, json.dumps(payload, ensure_ascii=False), int(time.time())))
    except Exception:  # noqa: BLE001
        pass


def artifact_read(task_id: str, slot: str):
    """Missing is a valid result. A failed read or invalid record must stop a guarded transition."""
    rows = _db_mod.get_db().query(
        "SELECT payload FROM task_artifacts WHERE task_id=? AND slot=?", (str(task_id), str(slot)))
    return json.loads(rows[0]["payload"]) if rows else None


def artifact_get(task_id: str, slot: str):
    try:
        return artifact_read(task_id, slot)
    except Exception:  # noqa: BLE001
        return None


def artifacts_of(task_id: str) -> dict:
    """Every stored part of one task's result, keyed by slot. What rebuilds a pruned sheet."""
    out: dict = {}
    try:
        rows = _db_mod.get_db().query(
            "SELECT slot, payload FROM task_artifacts WHERE task_id=?", (str(task_id),))
        for r in rows:
            slot, raw = r["slot"], r["payload"]
            try:
                out[slot] = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        return {}
    return out


_PATH = re.compile(r"^\$(\.[a-z_]+)+$")


def _expected(expect: dict) -> tuple[str, list]:
    """The WHERE of a compare-and-set on a slot's payload: every json path still is its value (None: absent)."""
    if not all(_PATH.match(str(p)) for p in expect):
        raise ValueError(f"not a payload path: {list(expect)!r}")
    return " AND ".join(f"json_extract(payload, '{p}') IS ?" for p in expect), list(expect.values())


def _put_artifact(cur, tid, slot, value, now):
    cur.execute("INSERT INTO task_artifacts (task_id, slot, payload, created_at) VALUES (?,?,?,?) "
                "ON CONFLICT(task_id, slot) DO UPDATE SET payload=excluded.payload, created_at=excluded.created_at",
                (tid, slot, json.dumps(value, ensure_ascii=False), now))


def _move_artifact(cur, tid, sl, body, now, expect, waits_on, archive):
    """Use the caller's transaction so a task transition and its evidence commit together."""
    if expect is None:
        cur.execute("INSERT INTO task_artifacts (task_id, slot, payload, created_at) VALUES (?,?,?,?) "
                    "ON CONFLICT(task_id, slot) DO NOTHING", (tid, sl, body, now))
    else:
        where, args = _expected(expect)
        if waits_on is not None:
            where += (" AND EXISTS (SELECT 1 FROM tasks t WHERE t.id=task_artifacts.task_id AND t.state='waiting'"
                      " AND t.ask_id=? AND t.waiting_for='user_answer' AND t.waiting_since IS ? AND t.deadline IS ?"
                      " AND t.lives_until IS ? AND (? IS NULL OR ? > CAST(strftime('%s','now') AS INTEGER)))")
            args += [*waits_on, waits_on[-1]]
        cur.execute("UPDATE task_artifacts SET payload=?, created_at=? WHERE task_id=? AND slot=? AND " + where,
                    (body, now, tid, sl, *args))
    moved = cur.rowcount == 1
    if moved and archive is not None:
        kept = archive[2]
        if archive[1] is not None:
            got = cur.execute("SELECT payload FROM task_artifacts WHERE task_id=? AND slot=?",
                              (tid, str(archive[0]))).fetchone()
            kept = json.loads(got[0]) if got else {}
            kept[str(archive[1])] = archive[2]
        _put_artifact(cur, tid, archive[0], kept, now)
    return moved


def artifact_move(task_id: str, slot: str, payload, *, expect: dict | None = None, waits_on: tuple | None = None,
                  archive: tuple | None = None) -> bool | None:
    """Compare and set one artifact, optionally archiving evidence in the same transaction.
    Missing expect requires an empty slot. waits_on binds the question, both clocks and effective policy deadline.
    True commits, False loses the race, None signals a storage failure."""
    tid, sl = str(task_id or "").strip(), str(slot or "").strip()
    if not tid or not sl:
        return None
    body, now = json.dumps(payload, ensure_ascii=False), int(time.time())
    try:
        with _db_mod.get_db().cursor() as cur:
            return _move_artifact(cur, tid, sl, body, now, expect, waits_on, archive)
    except Exception as e:  # noqa: BLE001 — not moved, and not lost either: the caller does not run
        logger.warning(f"tasks_store: move of {task_id}/{slot} failed: {e!r}")
        return None


def archive_receipt(uid: str, slot: str, by: str, state: str, fields: dict) -> bool:
    """Settle a superseded reservation under the same write lock that protects archive replacement."""
    with _db_mod.exclusive(_db_mod.get_db()) as cur:
        row = cur.execute("SELECT payload FROM task_artifacts WHERE task_id=? AND slot=?", (uid, slot)).fetchone()
        for art in (archive := json.loads(row[0]) if row else {}).values():
            claim = art.get("claim") or {}
            if claim.get("state") == "started" and (claim.get("by") or {}).get("id") == by:
                claim.update(state=state, receipts={**claim["receipts"], state: time.time()})
                art.update(fields, rev=art["rev"] + 1)
                cur.execute("UPDATE task_artifacts SET payload=? WHERE task_id=? AND slot=?",
                            (json.dumps(archive, ensure_ascii=False), uid, slot))
                return True
    return False


def artifacts_in(slot: str) -> list[tuple[str, dict]]:
    """(task, payload) of slot `slot` across every task: read only at boot (`answer_claim.reconcile`)."""
    try:
        return [(r["task_id"], json.loads(r["payload"])) for r in _db_mod.get_db().query(
            "SELECT task_id, payload FROM task_artifacts WHERE slot=?", (str(slot),))]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"tasks_store: scan of {slot} failed: {e!r}")
        return []
