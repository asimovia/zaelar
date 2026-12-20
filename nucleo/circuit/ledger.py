"""nucleo/circuit/ledger.py — the SessionRecord ↔ durable task row seam (V2-728).

`memory/tasks_store.py` stores; this decides, in one place, three things and nothing else:
  1. **The durable id** — `task_id` restarts at 0 in every process, so the row's id is composed with `boot_id()`,
     as `sheets.sheet_id_for` composes the sheet's (V2-259).
  2. **The state vocabulary** — a worker's `queued|running|done|error|cancelled|relevada` read as a task's
     `pending|running|waiting|done|failed|cancelled` (`relevada` is NOT an ending; `waiting` is `waiting_on`).
  3. **The admission gate** — which escalations are the operator's commissions: deterministic, by origin and kind,
     never a model call.
"""
from __future__ import annotations

import re
import time

from loguru import logger

from memory import tasks_store as _ts
from nucleo.circuit import progress as _progress   # every door that moves a row says what it changed (`task_progress`)
from nucleo.runtime_ids import boot_id as _boot_id
ENDINGS = _ts.DONE_STATES   # the states a row ENDS in — the store's own, never a second copy
# What a task waits for, and the pulse's reads of the waits that are due, live in their own file (V2-851 §3).
from nucleo.circuit.waits import (ANSWER_WAIT_DAYS, ANSWER_WAIT_KEY, QUOTA, REPLY, USER_ANSWER, WORKER,  # noqa: F401
                                  WORKER_RESUME_AFTER_S, answer_wait_s, expired_waits,
                                  resumed, waiting, worker_died, worker_resumes_due)


def _settle(**kw) -> None:
    """Every ending below is written by `circuit.settle`, the one writer of `done|failed|cancelled` (V2-851 §3b)."""
    from nucleo import circuit
    circuit.settle(**kw)

#: Worker status → task state. `relevada` maps to `running` deliberately: a relay picks the same commission up
#: with a fresh worker, and painting it «done» for the seconds in between is how a task the operator is still
#: waiting for shows up in the finished list.
_STATE = {"queued": "pending", "running": "running", "done": "done",
          "error": "failed", "cancelled": "cancelled", "relevada": "running"}

#: Escalations the engine makes to itself. These get a row (the audit trail is worth having) but never the
#: counter, the list or a place in `task_recall` — the operator cannot have «told us about» a memory
#: consolidation. Keyed on the escalation's `src`/`kind`, both of which the caller already sets.
_INTERNAL_KINDS = frozenset({"memory", "dev"})
_INTERNAL_SRC = frozenset({"goal_unmet", "context_handoff", "provider_handoff", "auto_resume"})


def task_uid(task_id) -> str:
    """The DURABLE id of a commission. Same composition as `sheets.sheet_id_for`, on purpose: one errand is
    one sheet is one task, so the two ids are trivially joinable when reading a trail by hand."""
    return f"{_boot_id()}-{str(task_id or '').strip()}"


def number_of(task_id) -> int:
    """The number his errand `task_id` was born with (`born`): what the turn that started it says. 0 when it has none."""
    return int((_ts.task_get(task_uid(task_id)) or {}).get("num") or 0)


def state_of(rec) -> str:
    """A live record's state in the task vocabulary. `waiting_on` wins: a worker parked on a question is
    `running` as far as the runtime is concerned, and that is precisely not what the operator needs to see."""
    status = str(getattr(rec, "status", "") or "queued")
    if str(getattr(rec, "waiting_on", "") or "") and status in ("queued", "running"):
        return "waiting"
    if status == "cancelled" and str(getattr(rec, "settled", "") or ""):
        return "done"                 # V2-831 T-29: his decision met its goal — ended, not cancelled
    return _STATE.get(status, "running")


def is_visible(kind: str = "", src: str = "", origin: str = "voz") -> bool:
    """Is this the operator's own commission? Deterministic: origin and kind, no model, no heuristics.

    The rule the operator set (2026-09-20): the list is HIS commissions, and the internal ones show only
    behind the `⚙ todo` switch — which he needs during a manual test, when «why is the agent busy» is exactly
    the question.
    """
    if str(kind or "").strip().lower() in _INTERNAL_KINDS:
        return False
    if str(src or "").strip().lower() in _INTERNAL_SRC:
        return False
    return str(origin or "voz").strip().lower() not in ("worker",)


#: A row born IN the turn (V2-844 F1a): the errand exists, with its id, its sheet and his whole request, before any
#: worker is dispatched. Off the board (`visible` False) until the dispatcher ADOPTS it — `opened` writes the same uid
#: (`task_uid` of the same id), so the row the turn was born with is the one that goes on, its birth kept; a fast pass
#: that delivers closes it, a launch folded into another errand forgets it, the reconciler forgets one nobody adopted.
STARTING = "starting"

#: The errand's CARD (V2-878 §1), kept in the row's `progress` JSON under this key: his words (`heard`, the whole
#: sentence that commissioned it; `part` = which of several errands of that sentence, absent for one), how it was born
#: (`verb`: new · continue · correct) and when he last named it (`last_mention_ts`). On the ROW, so a restart or a
#: suspend keeps it and every reader — Flash, the flow judge, the worker — reads the same one. Its `state` is the row's
#: own column, read beside it (`card`), never a second copy.
CARD = "card"


def renewed_asks(card: dict) -> set[str]:
    """Only questions explicitly recovered on this row, including the former single id."""
    ids = card.get("renewed_ask") or []
    return {ids} if isinstance(ids, str) else set(ids)


def card_of(ctx: dict | None, *, verb: str = "new", now: float | None = None) -> dict:
    """The card an errand is born with, from its commission's context: `said` (his whole sentence) or `heard`."""
    ctx = dict(ctx or {})
    out = {"heard": " ".join(str(ctx.get("said") or ctx.get("heard") or "").split())[:600],
           "verb": verb, "last_mention_ts": int(time.time() if now is None else now)}
    if ctx.get("operator_iv") and out["heard"] and len(" ".join(str(ctx.get("said") or "").split())) <= 600:
        out["operator_iv"] = ctx["operator_iv"]
    if ctx.get("part") is not None:
        out["part"] = int(ctx.get("part") or 0)
    return out


def card(uid: str) -> dict:
    """The errand's card with its row's state (`state`, `waiting_for`); {} when there is no row. Never raises."""
    try:
        row = _ts.task_get(str(uid or "").strip()) if uid else None
    except Exception as e:  # noqa: BLE001 — a reader never breaks a turn
        logger.debug(f"ledger: app of {uid} unreadable — {type(e).__name__}: {e}")
        row = None
    if not row:
        return {}
    c = (row.get("progress") or {}).get(CARD) or {}
    return {**c, "state": str(row.get("state") or ""), "waiting_for": str(row.get("waiting_for") or "")}


def card_written(uid: str, *, keep_heard: bool = True, **fields) -> None:
    """Merge `fields` into the row's card. `keep_heard`: a heard already there is his first word on it and stays."""
    uid = str(uid or "").strip()
    row = _ts.task_get(uid) if uid else None
    if row is None:
        return
    progress = dict(row.get("progress") or {})
    old = dict(progress.get(CARD) or {})
    new = {k: v for k, v in fields.items() if v is not None and v != ""}
    if keep_heard and old.get("heard"):
        new.pop("heard", None)
        new.pop("operator_iv", None)
        new.pop("part", None)
    if all(old.get(k) == v for k, v in new.items()):
        return
    if not _queue().wrote(uid, "progress", progress={**progress, CARD: {**old, **new}}):
        _ts.task_patch(uid, progress={**progress, CARD: {**old, **new}})


def _queue():
    """The queue (INI-078): a row of it is written by signals, never patched here (`queue.wrote`)."""
    from nucleo import queue
    return queue


def born(task_id, request: str, ctx: dict | None = None) -> str:
    """Write the durable row of an errand born in the turn; its uid (which is also its sheet's id). Never raises."""
    ctx, uid, now = dict(ctx or {}), task_uid(task_id), int(time.time())
    before = _ts.task_get(uid)
    try:
        _ts.task_put({"id": uid, "title": "", "goal": str(request or "")[:200], "kind": str(ctx.get("kind") or "generic"),
                      "mode": "now", "state": STARTING, "visible": False, "origin": str(ctx.get("origin") or "voz"),
                      "surface": str(ctx.get("surface") or ""), "sheet": str(ctx.get("sheet") or uid),
                      "trace_id": str(ctx.get("trace") or ""), "parent_id": "", "created_at": now, "started_at": now}, if_absent=True)   # never rewinds a row the dispatcher moved on
    except Exception as e:  # noqa: BLE001 — the dispatcher still writes a row when it opens the errand
        logger.debug(f"ledger: errand {uid} not born durable — {type(e).__name__}: {e}")
    if is_visible(kind=str(ctx.get("kind") or ""), src=str(ctx.get("src") or ""), origin=str(ctx.get("origin") or "voz")):
        _ts.numbered_at_birth(uid)      # his errand has its number from birth: the one his receipt and every list say
    if before is None:                   # a row the dispatcher already moved on was not born here
        card_written(uid, **card_of(ctx, now=now))
        _progress.changed(uid, "born", None, snapshot=True)
    return uid


def unborn(uid: str) -> None:
    """A row born in the turn that never became its own errand (folded, refused, parked): it goes. A row the dispatcher
    already adopted is never touched."""
    uid = str(uid or "").strip()
    row = _ts.task_get(uid) if uid else None
    if row and str(row.get("state") or "") == STARTING:
        _ts.task_forget(uid)
        _progress.gone(uid, "unborn", row)


def first_rung_delivered(uid: str, n: int = 0) -> None:
    """The turn's fast pass delivered: the errand is over at its first rung, no worker, off the board."""
    uid = str(uid or "").strip()
    if uid and str((_ts.task_get(uid) or {}).get("state") or "") == STARTING:
        _settle(row=uid, state="done", why="delivered_in_turn", outcome=str(n))


def opened(rec, ctx: dict | None = None) -> str:
    """A relay inherits its original task id and updates that same row across providers."""
    ctx = dict(ctx or {})
    inherited = str(ctx.get("task_uid") or "").strip()
    uid = inherited or task_uid(getattr(rec, "task_id", ""))
    try:
        rec.uid = uid
    except Exception:  # noqa: BLE001 — a record that will not take an attribute is still worth recording
        pass
    now = int(time.time())
    if inherited and _ts.task_get(inherited):
        # Continuation: the name, the goal and the origin are the ORIGINAL commission's and must not be
        # overwritten by the relay's rewritten brief (which carries «[HARNESS] This was left NOT done…»).
        _sh = str(getattr(rec, "sheet", "") or "")      # V2-797: a continuation never blanks the row's sheet
        _tr = _trace_of(rec, ctx, before := _ts.task_get(inherited))
        _kind = str(getattr(rec, "kind", "") or "generic")
        _sh, _tr = _sh or str(before.get("sheet") or ""), _tr or str(before.get("trace_id") or "")
        # Archived rows reject progress. Reopen and spend the retry in one write so
        # a failure between writes cannot leave a live task with an unbounded budget.
        change = {}
        if before.get("state") == "failed" and ctx.get("src") == "web_resume":
            change["attempts"] = int(before.get("attempts") or 0) + 1
        if before.get("owner"):
            if before.get("state") in _queue().ARCHIVED:
                if ctx.get("renewed_at"):
                    from nucleo.circuit import asker, declined
                    progress = before.get("progress") or {}
                    aid = declined(inherited).get("ask_id") or asker.artefact(inherited).get("ask_id")
                    current = {**(progress.get(CARD) or {}), "renewed_at": ctx["renewed_at"]}
                    if aid:
                        current["renewed_ask"] = sorted(renewed_asks(current) | {aid})
                    change["progress"] = {**progress, CARD: current}
                _queue().signal(inherited, "reopen", by="owner", **change)
            _queue().wrote(inherited, "progress", sheet=_sh)
        else:
            _ts.task_patch(inherited, state="running", kind=_kind, sheet=_sh, trace_id=_tr, finished_at=None,
                           outcome="", **change)
        _born(rec, ctx)                  # V2-835 T4 — a relaunch takes the commission's end state from this row
        card_written(inherited, **card_of(ctx, verb="correct" if ctx.get("replaces") else "continue", now=now))
        _progress.changed(inherited, "opened", before, snapshot=True, harness=True)
        return uid
    before = _ts.task_get(uid)
    if is_visible(kind=str(getattr(rec, "kind", "") or ""), src=str(ctx.get("src") or ""),
                  origin=str(ctx.get("origin") or "voz")):
        # HIS commission is a task of the queue: born pending, it waits for its turn (`nucleo/queue/lanes`)
        from nucleo import queue
        goal = str(getattr(rec, "goal", "") or "")      # it lives as long as his order says, when it says (`lives_for`)
        queue.add("worker", str(getattr(rec, "title", "") or ""), goal=goal, lives_until=queue.lives_for(goal),
                  kind=str(getattr(rec, "kind", "") or "generic"), origin=str(ctx.get("origin") or "voz"),
                  trace=_trace_of(rec, ctx), task_id=uid, surface=str(getattr(rec, "surface", "") or ""),
                  sheet=str(getattr(rec, "sheet", "") or ""), visible=True, parent_id=str(ctx.get("parent_task_uid") or ""))
    else:                                # an internal one (memory, dev, the engine's own) is not a task of the queue
        _ts.task_put({
            "id": uid,
            "title": str(getattr(rec, "title", "") or ""),
            "goal": str(getattr(rec, "goal", "") or ""),
            "kind": str(getattr(rec, "kind", "") or "generic"),
            "mode": "now",
            "state": "running" if state_of(rec) == "running" else "pending",     # opened live; it ends through settle
            "visible": is_visible(kind=str(getattr(rec, "kind", "") or ""), src=str(ctx.get("src") or ""),
                                  origin=str(ctx.get("origin") or "voz")),
            "origin": str(ctx.get("origin") or "voz"),
            "surface": str(getattr(rec, "surface", "") or ""),
            "sheet": str(getattr(rec, "sheet", "") or ""),
            "trace_id": _trace_of(rec, ctx),
            "parent_id": str(ctx.get("parent_task_uid") or ""),
            "created_at": int(getattr(rec, "started", now) or now),
            "started_at": now,
        })
    card_written(uid, **card_of({**ctx, "heard": ctx.get("heard") or getattr(rec, "heard", "")},
                                verb="correct" if ctx.get("replaces") else "new", now=now))
    _born(rec, ctx)
    _progress.changed(uid, "opened", before, snapshot=True, harness=True)
    return uid


def _trace_of(rec, ctx: dict, row: dict | None = None) -> str:
    """The trace of the turn a commission came from (V2-851 F1a): the record's, its escalation's, the row's own.
    Rows carried "" when only the record was asked — and a row no flow names cannot be joined to its turn."""
    return str(getattr(rec, "trace_id", "") or ctx.get("trace") or (row or {}).get("trace_id") or "")


def _born(rec, ctx: dict) -> None:
    # V2-776 L1 — the errand's END STATE is born here, where every commission is recorded: opened and persisted
    # when the escalation brought it, asked for once when it did not, and told to the worker either way.
    try:
        from nucleo.circuit import spec as _spec
        _spec.born(rec, ctx)
    except Exception:  # noqa: BLE001
        pass


def started(rec) -> None:
    """The worker actually BEGAN (V2-776 D1). Until this a row was written `pending` at dispatch and nothing
    moved it to `running` — the worker's own status lived only in RAM — so every normal errand read as
    «queued» in the store for its whole life, and anything reading the store could not tell a task at work
    from one nobody had started."""
    uid = str(getattr(rec, "uid", "") or "")
    before = _ts.task_get(uid) if uid else None
    if before is None:
        return
    _tr = str(getattr(rec, "trace_id", "") or "")      # the dispatcher learns the trace by the time it starts
    if before.get("owner"):              # a task of the queue: its lane started it (`lanes.tick`)
        return
    _ts.task_patch(uid, state="running", started_at=int(time.time()), **({"trace_id": _tr} if _tr else {}))
    _progress.changed(uid, "started", before)


def status_written(live: dict, *, now: float | None = None) -> None:
    """Copy one live session's STATE into its durable row (V2-776 D1). `live` is an `active_sessions()` entry.

    The pulse calls this on its 15-second beat — the same clock that already speaks «sigue con ello» — so the
    row changes a few times a minute, never per event (`tasks_store`'s «two write rates» rule holds). What it
    buys: the pulse, FlashBrain and observability read ONE durable answer to «where is this worker and when did it
    last show a sign of life», instead of a RAM dict a restart empties and observability cannot see at all."""
    uid = str((live or {}).get("uid") or "")
    before = _ts.task_get(uid) if uid else None
    if before is None:
        return
    # A sampled process can be older than a committed question or the answer that already released it.
    if live.get("question_parked") or before.get("ask_id") and before.get("state") == "waiting":
        return
    progress = {k: live.get(k) for k in ("done", "total", "pct", "note", "plan", "waiting_on", "ask", "backend")
                if live.get(k) not in (None, "", [], -1)}
    if (before.get("progress") or {}).get(CARD):                 # V2-878 §1: the beat never wipes the errand's card
        progress[CARD] = before["progress"][CARD]
    beat = {"phase": str(live.get("phase") or "")[:160], "progress": progress,
            "heartbeat_at": int(live.get("heartbeat_at") or 0) or None,
            "reported_at": int(live.get("reported_at") or 0) or None}
    if before.get("owner"):              # a task of the queue: the beat is a signal of its owner
        _queue().wrote(uid, "progress", **beat)
    else:
        _ts.task_patch(uid, phase=beat["phase"], progress=progress, heartbeat_at=beat["heartbeat_at"],
                       reported_at=beat["reported_at"])
    _progress.changed(uid, "status_written", before)         # a beat that changed nothing but its clocks emits nothing
    if str(live.get("waiting_on") or "") == "user":          # V2-851: a worker parked on his answer WAITS, on the row
        waiting(uid, USER_ANSWER, ask=str(live.get("ask") or ""), now=now)
    elif before.get("state") == "waiting":
        resumed(uid)


def withdrawn(rec) -> None:
    """A row for a commission that never became one: it stopped at a CONFIRMATION gate (V2-007 danger,
    V2-757 widget) before any worker started. The operator's «sí» dispatches a NEW commission with its own
    row, so this one would stay `pending` forever — measured 2026-09-27: two accountancy-widget rows sat
    «pending» for hours after the widget gate asked, the operator said «Yes», and a fresh task ran and died.
    The question itself waits on the record's own row (`dispatch.confirm.park`)."""
    uid = str(getattr(rec, "uid", "") or "")
    if uid:
        row = _ts.task_get(uid)
        _ts.task_forget(uid)
        _progress.gone(uid, "withdrawn", row)


def ended_early(rec, *, state: str, outcome: str = "") -> None:
    """A commission that ended BEFORE its worker started (provider chain asleep, cancelled in the pool
    queue). `closed()` cannot be used: it reads the worker's status, and these paths set `done` on the record
    to reuse the one-liner delivery — which would paint a launch that never happened as a success."""
    uid = str(getattr(rec, "uid", "") or "")
    if not uid or _ts.task_get(uid) is None:
        return
    _settle(row=uid, state=state, outcome=outcome or str(getattr(rec, "result_summary", "") or ""))


#: A worker commission's durable id: `<boot_id>-<seq>` (see `task_uid`). Lists, errands and scheduled jobs
#: have their own namespaced ids and their own owners, so the reconciler never touches them.
_WORKER_UID = re.compile(r"^([0-9a-f]{6})-\d+$")
#: An inline request's row (`nucleo/request/model.py`): `<boot_id>-i<seq>`.
_INLINE_UID = re.compile(r"^([0-9a-f]{6})-i\d+$")


def reconciled(live_uids, *, now: float | None = None, grace_s: float = 60.0) -> int:
    """Close the worker rows that say «alive» while no live session carries them. Returns how many.

    The store is only worth reading if it cannot lie, and it could: every early exit that skipped `closed()`
    left a row live forever, and a row from a previous boot was only settled if the boot's rehydrate knew about
    it. The pulse calls this, so the fix does not depend on every exit path remembering (a rule each caller
    has to remember is not a rule). `grace_s` covers the seconds of a relay, when the old session has ended
    and the new one — carrying the same uid — has not registered yet."""
    now = float(now if now is not None else time.time())
    live = {str(u) for u in (live_uids or ()) if u}
    n = 0
    for row in _ts.tasks_where(states=(*_ts.LIVE_STATES, STARTING), modes=("now",), visible_only=False, limit=500):
        uid = str(row.get("id") or "")
        if row.get("waiting_for") or uid in live or row.get("owner"):
            continue                # a task that WAITS is carried by nobody on purpose; its deadline ends it (V2-851);
            #                         a task of the queue is the queue's: its lane runs it, its boot takes it back
        mi = _INLINE_UID.match(uid)    # …and one a worker carries is alive, whatever its id says (an answered inline row)
        if mi:
            if mi.group(1) != _boot_id():
                n += settle_unclaimed(uid, "interrumpido por un reinicio del motor", now)
            continue                # this boot's inline rows are the circuit's: its pulse holds their spec
        m = _WORKER_UID.match(uid)
        if not m:
            continue
        if m.group(1) == _boot_id():
            if now - float(row.get("started_at") or row.get("created_at") or now) < grace_s:
                continue
            outcome = "terminó sin cerrarse (ningún worker la llevaba)"
            if row.get("state") == STARTING:      # born in a turn, never adopted: it never became an errand
                _ts.task_forget(uid)
                _progress.gone(uid, "reconciled", row)
                n += 1
                continue
        else:
            outcome = "interrumpido por un reinicio del motor"
        n += settle_unclaimed(uid, outcome, now)
    return n


def restore_remote_wait(uid: str) -> bool:
    """A remote job may have taken ownership before the worker could register its wait."""
    from nucleo import mesh_dialog, mesh_jobs, runtime_ids
    link = _ts.artifact_read(uid, "mesh_thread") or {}
    t = mesh_dialog.thread(link.get("id"))
    if not t or t.get("row") != uid or not (job := t.get("job")) or job.get("orphan") or t.get("handoff"):
        return False
    if not t.get("notify") and (job.get("done") or t.get("pending")):
        if not t.get("waking") or link.get("evaluated") or t["waking"] == runtime_ids.process_token():
            return False
    if not mesh_dialog.current(t, expired_result=True):
        return False
    row = _ts.task_get(uid, strict=True) or {}
    if row.get("waiting_for") or row.get("state") not in ("pending", "running"):
        return True
    return waiting(uid, mesh_jobs.WAIT)


def claim_wait(row: dict, expected: str) -> bool:
    """Only the wait that produced this return may yield the row to its next worker."""
    uid = row["id"]
    if row.get("owner"):
        return (_queue().signal(uid, "back", by="owner", _from_wait=expected)
                and (_ts.task_get(uid, strict=True) or {}).get("state") == "pending")
    return _ts.task_claim(uid, "waiting", "running", waiting_for=expected)


def settle_unclaimed(uid: str, outcome: str, now: float) -> int:
    """A live row nobody carries any more — an inline row of a previous boot (V2-778 F3-26), or a queue row with no
    worker session — is judged ONCE from the spec copy on the row before it is failed: met if the end state holds
    now, otherwise closed with `outcome`. A worker that died after doing the job is not a failed job (2026-11-18:
    a sent message closed as `failed` because its worker's process was gone, its spec met half an hour earlier).
    No voice here: whatever this was about, the operator is in a different moment now — the queue's sweep, which
    finds an orphan of its own lanes the same way (`queue/sweep.orphans`), has the pulse say its line. A row with a
    worker session is not judged here: its worker is resumed once, then it is `worker_lost` (CRIT-T2f)."""
    if restore_remote_wait(uid):
        return 0
    if __import__("nucleo.request.errand_end", fromlist=["x"]).worker_gone(uid, outcome):
        return 1
    try:
        from nucleo.circuit import spec as _spec
        e = _spec.of_task(uid)
        if e and _spec.attest(dict(e), now=now) is True:
            from nucleo import circuit as _circuit
            _circuit.settle(row=uid, verdict="met")
            return 1
    except Exception as ex:  # noqa: BLE001 — an unreadable spec is just an interrupted request
        logger.debug(f"tasks: inline spec of {uid} not readable after restart ({ex})")
    _settle(row=uid, state="failed", outcome=outcome, now=now)
    return 1


def retitled(rec) -> None:
    """The NAME arrived (V2-530 composes it asynchronously, seconds after the sheet opened). Without this the
    row keeps the provisional clip forever — and the title is half of what `task_search` matches on."""
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return
    before = _ts.task_get(uid)
    if not _queue().wrote(uid, "progress", title=str(getattr(rec, "title", "") or "")):
        _ts.task_patch(uid, title=str(getattr(rec, "title", "") or ""))
    _progress.changed(uid, "retitled", before)


def closed(rec, *, outcome: str = "") -> None:
    """The commission is over: its state, its outcome, and its RESULT are recorded.

    A relay is NOT over — `relevada` maps to `running`, so the row stays live while the baton is in the air,
    which is what the operator is actually waiting on, and nothing is snapshotted yet.
    """
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return
    # THE FENCE. A reset kills the live workers and then wipes the board; a kill is a signal, so the dying
    # worker's finish path lands MILLISECONDS LATER and used to write its own tombstone onto the fresh slate
    # — the operator reset, and the one thing «Hechas» showed was the search his reset had just cancelled
    # (seen live 2026-08-31, V2-084). The ledger fenced that with a stored «cleared at» timestamp and a
    # comparison in every writer. Here the question is asked directly instead: does this task still exist?
    # A row the reset deleted is not one to be closed, and reordering the reset would only narrow the
    # window, never shut it, because the worker's death is not ours to sequence.
    before = _ts.task_get(uid)
    if before is None:
        return
    if __import__("nucleo.request.send_receipt", fromlist=["x"]).followed(uid):
        return                             # its send is followed: the connector's receipt ends this row, alone
    if getattr(rec, "parked", False) and (getattr(rec, "parking_question", "") or getattr(rec, "ask_corr", "")):
        return  # The question owns this transition, even if its answer arrived before process exit.
    if before.get("state") == "waiting" and before.get("waiting_for") == QUOTA:
        return                             # it waits for the quota: its session ended, the task did not
    state = state_of(rec)
    if state in _ts.LIVE_STATES:           # a relay or a parked worker is not over: its live state, nothing more
        if before.get("owner"):            # a task of the queue: its state is its lane's
            return
        _ts.task_patch(uid, state="waiting" if state == "waiting" else "pending" if state == "pending" else "running")
        _progress.changed(uid, "closed", before)
        return
    from nucleo.circuit import ending
    said, cause = outcome or ending.outcome(rec), str(getattr(rec, "ending_why", "") or "")
    kept_result(rec)                     # BEFORE the ending: a task of the queue leaves a pill naming its artifacts
    _settle(row=uid, state=state, outcome=said, extra={
        "error_class": str(getattr(rec, "error_class", "") or "") if state == "failed" else "",
        # V2-776 M3 — the circuit's verdict (`circuit.close` set it on the record), never the worker's word
        "verdict": _ending_verdict(rec)}, why=cause)   # V2-968 C9: the cause the circuit named (a cut)
    if not before.get("owner"):          # a task of the queue left its ONE pill when it was archived (`queue`)
        remembered(rec, state=state, outcome=said)


def _ending_verdict(rec) -> str:
    """Only an ENDING reaches the row's verdict (a relaunch is a new start, not how this one ended)."""
    from nucleo.circuit import verdict as _verdict
    v = _verdict.of(getattr(rec, "verdict", ""))
    return v.name if v is not None and v.ending else ""


def kept_result(rec) -> None:
    """Copy this errand's sheet into `task_artifacts`, so the RESULT outlives the sheet.

    The results sheets are capped (`widgets/results/sheet_names.py` prunes past eight), so the ninth search deleted the
    first one's report. The sheet stays the thing on screen; this is the copy the task owns, under the same id
    (`sheet_of(rec)` and `task_uid` compose the same string). The rejected rows travel with the rest (V2-728).
    """
    uid = str(getattr(rec, "uid", "") or "")
    sheet = str(getattr(rec, "sheet", "") or "")
    if not uid or not sheet:
        return
    try:
        from widgets.results import data as _sheet
        payload = _sheet.view_data(sheet)
    except Exception:  # noqa: BLE001 — a snapshot that failed must not change how the errand ended
        return
    if not isinstance(payload, dict) or not payload:
        return
    # The report itself, whole. Split by SLOT so «enséñame los descartados» need not load the kept ones, and
    # so the criteria —what `jev.select_many` scores a later question against— can be read on their own.
    _ts.artifact_put(uid, "result", {k: v for k, v in payload.items()
                                     if k not in ("criteria", "sources", "process", "rejected")})
    for slot in ("criteria", "sources", "process"):
        if payload.get(slot):
            _ts.artifact_put(uid, slot, payload[slot])
    # …and what was REJECTED: the rows with their reasons, plus the breadth the worker reported. Both, and
    # they are not the same number: `considered` counts everything it looked at (including what it never
    # bothered to write down), `rows` is what it argued about. Stored even when the rows are empty, because
    # «mirados 50, guardados 5, y no dijo por qué de ninguno» is itself a true and readable answer.
    rows = payload.get("rejected") if isinstance(payload.get("rejected"), list) else []
    considered, kept = int(getattr(rec, "considered", -1) or -1), int(getattr(rec, "kept", -1) or -1)
    if considered >= 0 or kept >= 0 or rows:
        _ts.artifact_put(uid, "considered", {"considered": considered, "kept": kept, "rows": rows})


def remembered(rec, *, state: str = "done", outcome: str = "") -> None:
    """Write the closed commission into CENTRAL MEMORY as one pill: `[task:<uid>] <day> · <title> — <outcome>`.

    `task_search` answers «which task do these WORDS name»; recall answers «what bears on what he just said», on every
    turn — and before this the tasks were invisible to it («¿encontraste algo de pisos?» found the talk, not the
    errand). A NORMAL pill through `memory.write`, so its concept edges join it to everything else about the subject.
    SUPERSEDE, not append: `task_trace_ids` retires the earlier chapters of a commission that closed more than once.
    `meta.task_id` makes it actionable (`widgets/results/rehydrate.sheet_from_task` reopens the report).
    """
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return
    title = str(getattr(rec, "title", "") or "").strip()
    goal = str(getattr(rec, "goal", "") or "").strip()
    name = title or goal
    if not name:
        return
    from nucleo.memory_agent import writer as _mw    # THE one gate: only a delivered verdict is remembered
    v, why = _mw.admits(uid, str(getattr(rec, "verdict", "") or ""), name)
    if why or state != "done":           # a delivered verdict on a row that did not end done is not one either
        return
    # The day it ended, his words and the result, nothing else: the memory is in his language, and a fixed frame
    # here would be one language's sentence in every pill. That it is a delivered commission is its kind (`result`),
    # which every reader prints or groups by; the day is data (ISO), for the readers that print the text alone.
    # The operator's OWN words (`goal`) are what a later reference paraphrases; the composed name is a summary of
    # them and does not always share a content word with what he said.
    said = [name[:160]] + ([outcome.strip()] if outcome and outcome.strip() != name else [])
    said += [f"«{goal[:200]}»"] if title and goal and goal != title else []
    line = f"[task:{uid}] {time.strftime('%Y-%m-%d', time.localtime())} · " + " — ".join(said)
    try:
        from memory import api as _memory
        _memory.write(line, kind=_mw.RESULT, level="mid", importance=0.55,
                      supersedes=_memory.task_trace_ids(uid) or None,
                      meta={"source": "task", "task_id": uid, "verdict": v, **_owner_of(uid),
                            "task_kind": str(getattr(rec, "kind", "") or ""), "task_state": state}, by="door")
    except Exception:  # noqa: BLE001 — a commission that finished is not undone by a memory that did not
        return


def _owner_of(uid: str) -> dict:
    """`{owner}`: the piece that owns what the task acted on (V2-967-T5), from its declared end state; {} when none."""
    from nucleo.memory_agent import owner
    return {"owner": o} if (o := owner.of_task(uid)) else {}


# ── the operator's board ─────────────────────────────────────────────────────────────────────────────────
#: Which sub-tab of «Tareas» asks for what. A closed vocabulary, for the reason `surfaces.py` keeps one: an
#: open string drifts into a taxonomy nobody maintains and the frontend starts guessing.
SCOPES = ("live", "done", "recurring", "scheduled")


#: The board is HIS commissions; an inline request (V2-776 M1) is a row the prompt reads, shown only behind ⚙.
_BOARD_HIDDEN = ("inline",)


def board(scope: str = "live", *, show_all: bool = False) -> list[dict]:
    """The rows behind one sub-tab, with the live detail merged on top.

    This is the whole read path of the task board, and it lives in `nucleo/` rather than in the route for
    two reasons. The layering one: the HTTP surface should ask the brain for the board, not reach into the
    memory package — which is also what keeps `memory.tasks_store` down to a single production importer and
    the boundary ratchet honest. And the durable one: the row is what is TRUE (name, goal, state, hours),
    while the phase, the plan, the percentage and the question a worker is parked on change every second and
    live in RAM. Merging them anywhere else means two places that both half-know what a task is.
    """
    scope = (scope or "live").strip().lower()
    if scope not in SCOPES:
        scope = "live"
    if scope == "done":
        rows = _ts.tasks_where(states=_ts.DONE_STATES, modes=("now",), visible_only=not show_all,
                               limit=60, newest_first=True, exclude_kinds=() if show_all else _BOARD_HIDDEN)
    elif scope in ("recurring", "scheduled"):
        rows = _ts.tasks_where(states=("pending", "running", "waiting"), modes=(scope,),
                               visible_only=not show_all, limit=100)
    else:                  # his column: the queue's tasks in OPEN's order with their #n (S3), his errands among them
        rows = (_ts.tasks_where(states=_ts.LIVE_STATES, modes=("now",), visible_only=False, limit=100) if show_all
                else _queue().ordered())
        rows = list(rows) + _timed(running=True)    # a timed row only WHILE it fires, flagged (INI-090 S1 §4)
    if scope in ("recurring", "scheduled"):        # a timed row with what it does, when next, until when, last
        rows = [_timed_facts(r) for r in rows]
    if scope == "scheduled":       # a message for later is his scheduled work too: the queue's own rows (V2-953)
        try:
            from widgets.messages import held as _held, shape as _md
            rows = list(rows) + _held.board_rows(_md.load_db())
        except Exception as e:  # noqa: BLE001 — an unreadable queue costs its rows, never the list
            __import__("logging").getLogger("zaelar.ledger").warning(f"board: scheduled sends unreadable: {e!r}")
    if not rows:
        return []
    live: dict = {}
    try:
        from nucleo import dispatch
        live = {str(x.get("uid") or ""): x for x in dispatch.active_sessions() if x.get("uid")}
    except Exception:  # noqa: BLE001 — a board with no live detail is still a board
        pass
    phases: dict = {}
    try:
        from nucleo import errands
        phases = errands.live_phases()      # «esperando respuesta · quedan 2 h» — derived from a clock
    except Exception:  # noqa: BLE001
        pass
    # Does this finished row have a report to reopen? Only the «Hechas» list draws that button, and only it
    # pays for the question — one `task_artifacts` lookup per row. A button that opens nothing is worse than
    # no button, so it is not drawn on a guess: `has_results` is the answer, not an assumption about `kind`.
    reopenable = None
    if scope == "done":
        try:
            from widgets.results import rehydrate as _rehy
            reopenable = _rehy.has_results
        except Exception:  # noqa: BLE001 — no rehydrate module, no buttons; the list still reads
            reopenable = None
    out = []
    for r in rows:
        if r.get("state") == "waiting" and r.get("ask_id"):      # V2-886 D1: is its open question a card or dialogue?
            try:
                from nucleo.circuit import asker as _asker
                _art = _asker.artefact(str(r.get("id") or ""))
                r = {**r, "ask_kind": _asker.kind_of(_art),     # …and how he answers it: its buttons, a field
                     "ask_options": [str(o) for o in (_art.get("options") or []) if str(o or "").strip()],
                     "ask_reply": str(_art.get("reply") or "")}
            except Exception:  # noqa: BLE001 — unread: the screen keeps drawing it as before
                pass
        if reopenable is not None:
            r = {**r, "has_results": bool(reopenable(str(r.get("id") or "")))}
        det = live.get(str(r.get("id") or ""))
        if det:
            # `session` — the per-process id every SSE `task` event carries. The row's `id` is the durable one, so a
            # client that keys chips on the events and reconciles on the rows needs both, or each task is TWO chips
            # (demo 2026-10-22: «four processes» on the bar over one in the list).
            r = {**r, "session": str(det.get("id") or ""), "phase": det.get("phase") or r.get("phase") or "", "note": det.get("note", ""),
                 "pct": det.get("pct", -1), "plan": det.get("plan", []), "total": det.get("total", 0),
                 "done_steps": det.get("done", 0), "steps": det.get("steps", []),
                 "waiting_on": det.get("waiting_on", ""), "ask": det.get("ask") or r.get("ask") or "",
                 "paused": det.get("paused", False), "silent_s": det.get("silent_s", 0),
                 "considered": det.get("considered", -1), "kept": det.get("kept", -1),
                 "backend": det.get("backend", "")}
        elif r.get("id") in phases:
            r = {**r, "phase": phases[r["id"]]}
        out.append(r)
    return out


def _timed(*, running: bool) -> list[dict]:
    """The timed rows (`later`) firing now, each flagged `scheduled` with its fire number — never one at rest."""
    try:
        from nucleo.circuit import later
        return [_timed_facts(r) for r in later.live() if (r.get("state") == "running") == running]
    except Exception as e:  # noqa: BLE001 — the board still lists the queue's own tasks
        __import__("logging").getLogger("zaelar.ledger").warning(f"board: timed rows unreadable: {e!r}")
        return []


def _timed_facts(r: dict) -> dict:
    """A row of the board, with a timed row's own facts on it (`later.facts`: next from its clock, until, last, form)."""
    from nucleo.circuit import later
    if not later.mine(r):
        return r
    f = later.facts(r)
    return {**r, **f, "scheduled": True, "fire": f["fire_count"] + (1 if r.get("state") == "running" else 0)}


def interrupted(entry: dict) -> None:
    """A worker that a RESTART cut in half. Recorded as `failed`, with its own wording (V2-259/rehydrate).

    What must not happen is the thing that used to: the session vanished with the process and NOTHING said
    so — no event, no row, no word to the operator, who kept waiting for an answer that had stopped being on
    its way. A cut task is not a finished one and is not painted as one: `histRow` gives an interrupted row
    its own «✂» precisely so a restart can never read as a success.
    """
    tid = str((entry or {}).get("id") or "").strip()
    if not tid:
        return
    # The row the errand REALLY has: after a restart `task_uid(tid)` names the NEW boot's row, not this one.
    uid = str((entry or {}).get("uid") or "").strip() or task_uid(tid)
    now = int(time.time())
    said = "interrumpido por un reinicio del motor" + (f" — {entry['why']}" if entry.get("why") else "")   # F6
    if _ts.task_get(uid) is None:          # the row a cut worker never got: written live, then ended like any other
        _ts.task_put({"id": uid, "title": str(entry.get("goal") or ""), "goal": str(entry.get("goal") or ""),
                      "kind": str(entry.get("kind") or "generic"), "mode": "now", "state": "running",
                      "visible": True, "origin": "voz", "created_at": int(entry.get("started_at") or now),
                      "started_at": int(entry.get("started_at") or 0) or now})
    _settle(row=uid, state="failed", outcome=said, now=now)


def board_cleared() -> int:
    """«Empezamos de cero»: the reset wipes the operator's board. Returns how many rows went.

    BOTH halves, because both are «work in progress» from where he sits: what already finished, and what the
    reset itself just killed a second ago. Standing commitments (`scheduled`/`recurring`) are deliberately
    left alone — see `tasks_store.tasks_clear`.

    ONLY the reset button does this. The spoken «para todo» keeps the history on purpose: what it cancelled
    must be VISIBLE there as `cancelled`, which is a different thing from starting from zero.
    """
    return _ts.tasks_clear(states=_ts.DONE_STATES + _ts.LIVE_STATES, modes=("now",))


def pruned(max_age_days: float = 30.0, now: float | None = None) -> int:
    """Sleep-time hygiene, injected into the consolidator by `nucleo/pulse/loop.py`. See `tasks_store.tasks_prune`.

    Injected rather than imported by the consolidator for the reason the audit of 2026-08-23 fixed once
    already: `memory/` must not reach into `nucleo/`, and a lazy import inside a function is that reach with
    the evidence hidden one line lower. `now` is part of the HOOK's signature (the consolidator passes the
    sweep's clock so a sweep is reproducible), so it is accepted here even though the default is fine —
    a hook whose signature does not match its caller fails silently into the caller's `except`.
    """
    return _ts.tasks_prune(max_age_days, now=now)


# ── scheduled work (V2-005) ──────────────────────────────────────────────────────────────────────────────
def scheduled_uid(job_id) -> str:
    """The id the board's COPY of a scheduler clock had before INI-090 S1 F4 (`cron:<journal id>`): a timed row is
    now its own line, so only the migration reads it, to drop the old copies (`later_migrate.copies`)."""
    return f"cron:{str(job_id or '').strip()}"


# ── thin reads, so `memory.tasks_store` keeps ONE importer ───────────────────────────────────────────────
# `nucleo/errands/task_recall.py` and `widgets/results/rehydrate.py` both need to read the ledger, and both
# reaching in directly would make the memory boundary a three-caller seam rather than a one-caller one. The
# boundary ratchet (`tests/memory/unit/test_memory_boundary.py`) counts exactly that, and paying it by
# raising its ceiling would be the move its own docstring tells you not to make.
def store():
    """The task table, for the brain-side readers and writers of task rows that are not workers. Handed out from here
    so `memory.tasks_store` keeps one production importer (the memory boundary ratchet counts exactly that)."""
    return _ts


def recent(*, since: float, limit: int, exclude_kinds: tuple = ()) -> list[dict]:
    """What he asked lately and how it ended, newest first: the ONE reader a question about an errand is answered from."""
    return _ts.tasks_where(states=_ts.LIVE_STATES + _ts.DONE_STATES, modes=("now",), visible_only=True, limit=limit,
                           newest_first=True, exclude_kinds=exclude_kinds, since=since)


def search(query: str, limit: int = 5) -> list[dict]:
    """Finished commissions this phrase could be about, newest first. Lexical only — never a model."""
    return _ts.task_search(query, limit=limit)


def get(task_id: str) -> dict | None:
    return _ts.task_get(task_id)


def artifacts(task_id: str) -> dict:
    """Every stored part of one task's result, keyed by slot."""
    return _ts.artifacts_of(task_id)


def artifact(task_id: str, slot: str):
    return _ts.artifact_get(task_id, slot)
