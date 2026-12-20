"""Serialize queue transitions, positions and events. Archived outcomes remain available for recall."""
from __future__ import annotations

import threading
import weakref
import time

from loguru import logger
ID_PREFIXES = {"tsk": "a queue task (its #n the label)", "q-": "legacy: the queue row"}  # its ids' kinds (runtime_ids)

#: who runs a task of the queue; each one is a lane
OWNERS = ("worker", "send", "processor", "errand", "manager")
#: the conversation's own orders: reached only through the conversation (his words go to it), never by a `#n` or OPEN
CONVERSATION = "manager"
SENDERS = ("pulse", "owner", "him")
PENDING, RUNNING, WAITING = "pending", "running", "waiting"
#: the task leaves the queue (`done`/`failed`/`cancelled`): its row is archived in the state it ended in
ARCHIVE = "archive"
ARCHIVED = ("done", "failed", "cancelled")
ON_EXPIRY = "on_expiry"   #: the line an owner keeps in its row's `progress` for what running out of time MEANS
FOLLOWING = "following its receipt"  #: the phase of a row his yes ran (`follow`): nothing beats for it, its life ends it
#: state → the signals it accepts → the state they lead to; anything else is refused
JUMPS = {
    PENDING: {"start": RUNNING, "priority": PENDING, "move": PENDING, "progress": PENDING, "cancelled": ARCHIVE,
              "wait": WAITING,       # its start gate asks him first (the confirmation): it waits, never started
              "failed": ARCHIVE,     # it could not start (a provider asleep, a gate that refused it)
              "done": ARCHIVE},      # its end state already holds (its work was done before it ran again): no run
    RUNNING: {"wait": WAITING, "progress": RUNNING, "back": PENDING,
              "done": ARCHIVE, "failed": ARCHIVE, "cancelled": ARCHIVE},
    WAITING: {"back": PENDING, "progress": WAITING, "cancelled": ARCHIVE, "wait": WAITING,   # still beats; a new question
              "follow": RUNNING,     # his yes ran its act: the engine follows the receipt, which ends it
              "done": ARCHIVE, "failed": ARCHIVE},   # what it waited for came: an errand verified, or not
    # his words to a task archived a moment ago bring it back to the head of its lane, the same task (`recent`)
    **{s: {"reopen": PENDING} for s in ARCHIVED},
}
#: the columns each signal may carry; the rest of what a caller passes is not the signal's to write
FIELDS = {
    "reopen": ("progress", "attempts"),
    "progress": ("phase", "progress", "heartbeat_at", "reported_at", "error_class", "attempts", "session_id", "cwd",
                 "playbook", "sheet", "title", "deadline", "lives_until"),
    "wait": ("ask", "ask_id", "waiting_for", "deadline"), "start": ("lives_until",), "follow": ("lives_until", "phase"),
}
#: …and what a task is born with besides its words: where it shows and whose it is (read by the board and the sheets)
BIRTH = FIELDS["progress"] + ("surface", "visible", "parent_id", "started_at")

#: reentrant: a listener of a `queue/*` event that sends a signal of its own queues behind, never deadlocks
_lock = threading.RLock()
# A timer lives only as long as its callback. Even a pause followed by an immediate resume retires it.
deferred = weakref.WeakValueDictionary()
_first = ""  # One live handoff request. Persistent order alone never interrupts another task.


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


def _say(what: str, row: dict, by: str, **extra) -> None:
    """The one event of a signal, in the task's flow. Never raises: an event never decides the queue."""
    try:
        from voice import observer
        trace = str(row.get("trace_id") or "")
        observer.emit("queue", f"queue/{what}", role="system",
                      extra={"what": what, "task_id": str(row.get("id") or ""), "by": by,
                             "owner": str(row.get("owner") or ""), "num": row.get("num"), **extra,
                             **({"trace": trace} if trace else {})})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"queue: queue/{what} not emitted — {type(e).__name__}: {e}")


def _pending(owner: str, but: str = "") -> list[dict]:
    """The lane's pending tasks in their order (priority first, then position), without `but`."""
    return [r for r in _store().queue_rows(owner) if r.get("state") == PENDING and r.get("id") != but]


#: the one rule of «it's urgent» (Q-5): the highest priority, before every pending task of its lane
URGENT = 1


def _head(owner: str, but: str) -> tuple[int, float]:
    """Urgency, reordering and resumed work share one priority and position rule."""
    rows = _pending(owner, but)
    return URGENT, (min(float(r.get("position") or 0) for r in rows) - 1.0) if rows else float(time.time())


def _moved(row: dict, before: str) -> tuple[int, float] | None:
    """Insert before a pending neighbour, matching its priority."""
    rows = _pending(str(row["owner"]), str(row["id"]))
    ids = [str(r["id"]) for r in rows]
    if before == "first":
        i = 0
    elif before == "last":
        i = len(rows)
    elif before in ids:
        i = ids.index(before)
    else:
        return None
    prev, nxt = (rows[i - 1] if i > 0 else None), (rows[i] if i < len(rows) else None)
    if nxt is None:
        return ((int(prev.get("priority") or 0), float(prev.get("position") or 0) + 1.0) if prev
                else (int(row.get("priority") or 0), float(row.get("position") or 0)))
    p = int(nxt.get("priority") or 0)
    pos = float(nxt.get("position") or 0)
    if prev is not None and int(prev.get("priority") or 0) == p:
        return p, (float(prev.get("position") or 0) + pos) / 2.0
    return p, pos - 1.0


def add(owner: str, title: str, *, goal: str = "", kind: str = "", origin: str = "voz", trace: str = "",
        urgent: bool = False, task_id: str = "", **fields) -> str:
    """A new task of the queue, `pending` at the END of its lane (or first, `urgent`). Returns its id ("" if refused)."""
    if owner not in OWNERS:
        _say("refused", {"id": task_id, "owner": owner}, "owner", why=f"unknown owner «{owner}»")
        return ""
    import secrets
    tid = str(task_id or f"q-{int(time.time())}-{secrets.token_hex(3)}")
    with _lock:
        rows = _store().queue_rows(owner)
        last = max((float(r.get("position") or 0) for r in rows), default=0.0)
        row = {"id": tid, "title": str(title or goal)[:200], "goal": str(goal or title)[:8000],
               "kind": str(kind or owner), "state": PENDING, "origin": str(origin or "voz"), "trace_id": str(trace or ""),
               "owner": owner, "priority": 0, "position": last + 1.0, "created_at": int(time.time()),
               **{k: v for k, v in fields.items() if k in BIRTH}}
        row["num"] = _store().queue_insert(row)
        if not row["num"]:
            _say("refused", row, "owner", why="the task is already in the queue")
            return ""
        if urgent:
            row["priority"], row["position"] = _head(owner, tid)
            _store().queue_patch(tid, priority=row["priority"], position=row["position"])
        _say("add", row, "owner")
    return tid


def signal(task_id: str, what: str, *, by: str, **fields) -> bool:
    """Apply one signal. Only an accepted transition or a new worker retires the previous timer."""
    left = None
    try:
        with _lock:
            applied, left = _apply(str(task_id or ""), what, by, fields)
            if applied and (what not in ("priority", "move", "progress") or {"sheet", "attempts", "session_id"} & fields.keys()):
                deferred.pop(str(task_id), None)
    finally:
        if left is not None:                     # outside the lock: the pill never holds the queue
            _remember(*left)
    return applied


def _apply(tid: str, what: str, by: str, fields: dict) -> tuple[bool, tuple | None]:
    global _first
    row = _store().task_get(tid) if tid else None
    if not row or not row.get("owner"):
        _say("refused", {"id": tid}, by, signal=what, why="not in the queue")
        return False, None
    to = JUMPS.get(str(row.get("state") or ""), {}).get(what)
    if to is None or by not in SENDERS or ("_from_wait" in fields and row.get("waiting_for") != fields["_from_wait"]):
        _say("refused", row, by, signal=what, why=f"no jump «{what}» from «{row.get('state')}» by «{by}»")
        return False, None
    if to == ARCHIVE:
        if _first == tid:
            _first = ""
        # archived in the state it ended in, with its outcome: once — an archived task takes no more signals
        _store().queue_archive(tid, what, str(fields.get("outcome") or what))
        _say(what, row, by, outcome=str(fields.get("outcome") or "")[:400])
        from nucleo.queue import lanes
        lanes.left(tid)                      # an owner still waiting for its turn is never left waiting
        _next()
        return True, (row, what, str(fields.get("outcome") or ""))
    put = {k: v for k, v in fields.items() if k in FIELDS.get(what, ())}
    if what in ("back", "start") and row.get("phase") == FOLLOWING:    # relaunched: a worker runs it, nothing follows
        put = {"phase": "", "lives_until": None, **put}
    now = int(time.time())
    if what == "start":
        put["started_at"] = now
    elif what == "wait":
        put["waiting_since"] = now
    elif what == "reopen" or (what == "back" and "_behind" not in fields):
        put.update(waiting_for="", waiting_since=None, deadline=None, ask="", ask_id="")
        put["priority"], put["position"] = _head(str(row["owner"]), tid)
        if what == "reopen":
            put.update(outcome="", finished_at=None, lives_until=fields.get("lives_until"))
    elif what == "priority":
        put["priority"], put["position"] = (_head(str(row["owner"]), tid) if fields.get("urgent")
                                            else (0, float(row.get("position") or 0)))
    elif what in ("move", "back"):
        got = _moved(row, str(fields.get("_behind" if what == "back" else "before") or ""))
        if got is None:
            _say("refused", row, by, signal=what, why=f"«{fields.get('before')}» is not a pending task of its lane")
            return False, None
        put["priority"], put["position"] = got
    evidence = {"_receipt": fields["_receipt"]} if what in ("back", "follow", "wait") and fields.get("_receipt") else {}
    if what == "wait" and "_opening" in fields:
        evidence["_opening"] = fields["_opening"]
    if what in ("wait", "back") and "_artifact" in fields and not evidence:
        evidence["_artifact"] = fields["_artifact"]
    if not _store().queue_patch(tid, state=to, **put, **evidence) and evidence:
        return False, None
    if row["owner"] == "worker" and by == "him" and (
            (what == "priority" and fields.get("urgent") is True) or (what == "move" and fields.get("before") == "first")):
        _first = tid
    elif _first == tid and what != "progress":
        _first = ""
    _say(what, row, by, state=to,          # inside the lock: the events come out in the order signals applied
         changed={k: str(v)[:160] for k, v in put.items() if k not in ("progress", "ask")})
    if to == WAITING and what == "wait":
        _next()                              # a task that waits for him leaves its place: the next one starts now
    return True, None


def wrote(task_id: str, what: str, **fields) -> bool:
    """Route legacy task updates through their queue owner."""
    row = _store().task_get(str(task_id or "")) if task_id else None
    if not row or not row.get("owner"):
        return False
    signal(str(task_id), what, by="owner", **fields)
    return True


def _remember(row: dict, what: str, outcome: str) -> None:
    """Keep one short-lived record of the archived task for recall."""
    tid = str(row.get("id") or "")
    try:
        from memory import api as _memory
        name = str(row.get("title") or row.get("goal") or tid).strip()[:200]
        _memory.write(f"{name}: {(outcome or what).strip()[:600]}", kind="task", level="short", importance=0.3,
                      ttl_days=7, meta={"task_id": tid, "owner": str(row.get("owner") or ""), "state": what,
                                        "num": row.get("num"), "trace": str(row.get("trace_id") or ""),
                                        "artifacts": sorted(_store().artifacts_of(tid))}, by="door")
    except Exception as e:  # noqa: BLE001 — a task that ended is archived even when its pill is not written
        logger.debug(f"queue: the pill of {tid} not written ({e!r})")


#: how long an archived task is still listed with what is open, so his next words can bring it back: a rule with
#: readers (genesis `tasks.recent_window_min`, his own `global` row wins), never a constant
RECENT_KEY, RECENT_MIN = "recent_window_min", 60.0


def rule(key: str, default, now: float | None = None):
    """A global rule with readers (genesis `tasks.<key>`, his own `global` row wins); its default when unreadable."""
    try:
        import rules
        return rules.value([(0, rules.GLOBAL)], key, default, now=now)
    except Exception as e:  # noqa: BLE001 — an unreadable rule: the factory value stands
        logger.debug(f"queue: {key} unreadable ({e!r})")
        return default


def recent_window_s(now: float | None = None) -> float:
    return max(0.0, float(rule(RECENT_KEY, RECENT_MIN, now))) * 60.0


def recent(now: float | None = None, *, since: float | None = None) -> list[dict]:
    """Newest archived tasks still eligible for explicit recall."""
    from nucleo.workers import ended
    from nucleo.circuit import ending
    now = now or time.time()
    base = recent_window_s(now)
    cut = now - max(base, *ended.REOPEN_GRACE_S.values()) if since is None else since
    rows = [r for r in _store().queue_rows() if r.get("state") in ARCHIVED and float(r.get("finished_at") or 0) >= cut
            and r.get("owner") != CONVERSATION and not ending.refused(r)]
    if since is None:
        rows = [r for r in rows if now - float(r.get("finished_at") or 0) <= base
                or now - float(r.get("finished_at") or 0) <= ended.REOPEN_GRACE_S.get(ended.archived_end(r), 0.0)]
    return sorted(rows, key=lambda r: -float(r.get("finished_at") or 0))


def _next() -> None:
    """Its lane's running place is free: the next task starts now, not at the next beat (Q-5)."""
    try:
        from nucleo.queue import lanes
        lanes.tick()
    except Exception as e:  # noqa: BLE001 — the beat starts it anyway
        logger.debug(f"queue: the next task not started now ({e!r})")


def ordered() -> list[dict]:
    """Flatten the lane view in display order."""
    return [r for lane in view().values() for st in (RUNNING, WAITING, PENDING) for r in lane[st]]


def view() -> dict:
    """Running, pending and waiting rows per lane in persistent order."""
    out = {o: {RUNNING: [], PENDING: [], WAITING: []} for o in OWNERS}
    for r in _store().queue_rows():
        lane = out.get(str(r.get("owner") or ""))
        if lane is not None and r.get("state") in lane:
            lane[r["state"]].append(r)
    return out


from nucleo.queue.sweep import expired, lives_for, next_expiry  # noqa: E402,F401 — the pulse's sweep, read as the queue's
