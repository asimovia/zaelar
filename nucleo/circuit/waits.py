"""nucleo/circuit/waits.py — a task that WAITS, durably, and the pulse's reads of the waits that are due (V2-851 §3).

A row waits for his answer (`user_answer`, until `answer_wait_s` closes it), for its worker after a process died
(`worker`, resumed by id after a pause), or for anything else its writer names. The row says what for, since when
and until when, so a restart rehydrates the wait instead of burying it, and every change of what a row waits for
re-marks the wake report (the next wake instant may move). Re-exported by `nucleo/circuit/ledger.py`, the one door
callers use to the task rows.
"""
from __future__ import annotations

import time

from loguru import logger

from nucleo.circuit import progress as _progress


def _store():   # the task table through the ledger (one importer of `memory.tasks_store`); lazy: the ledger loads us
    return __import__("nucleo.circuit.ledger", fromlist=["x"]).store()


def _settle(**kw) -> None:
    """A wait that ends is written by `circuit.settle`, the one writer of `done|failed|cancelled` (V2-851 §3b)."""
    from nucleo import circuit
    circuit.settle(**kw)


#: What a task can wait for (V2-851 §3): `user_answer` (his answer), `reply`, `worker`, `send_echo`, `time` or `event:<topic>`.
#: The engine is the only writer of this field, so it is named by its writers, not filtered through a list here.
USER_ANSWER = "user_answer"
REPLY = "reply"   # a message really went out and the OTHER PARTY has the next word (an errand, INI-042 #26)

def waiting(task_id: str, waiting_for: str, ask_id: str = "", ask: str = "", *, now: float | None = None,
            quiet: bool = False, cls: str = "") -> bool:
    """The task WAITS, and the row says so durably (V2-851 §3): `state=waiting`, what for, since when, until when, and
    the question with its id when it waits for his answer — what a restart rehydrates instead of burying. The ask path
    calls this (`cls`: the event type of the act its question holds, which the wait's period is read for); the pulse's
    beat re-writes it for a worker parked on a question. While it waits for the same thing its clock and its deadline
    are kept (a beat never restarts them); an ended row is never re-opened. True when the row waits now."""
    uid, wf = str(task_id or "").strip(), str(waiting_for or "").strip()
    if not uid or not wf:
        return False
    row = _store().task_get(uid)
    if row is None or str(row.get("state") or "") in _store().DONE_STATES:
        return False
    now = time.time() if now is None else now
    same = (row.get("state") == "waiting" and row.get("waiting_for") == wf
            and (not ask_id or str(row.get("ask_id") or "") == ask_id))
    since = int(row.get("waiting_since") or 0) if same and row.get("waiting_since") else int(now)
    until = int(row["deadline"]) if same and row.get("deadline") else since + round(answer_wait_s(now, cls))
    if row.get("owner"):                 # a task of the queue (INI-078): it steps aside, and the next of its lane starts
        if same:
            return True
        return _queue_wait(uid, row, wf, since, until, ask_id, ask, quiet)
    _store().task_patch(uid, state="waiting", waiting_for=wf, waiting_since=since,
                   **({"deadline": until} if wf == USER_ANSWER else {}),
                   **({"ask_id": ask_id} if ask_id else {}), **({"ask": ask[:600]} if ask else {}))
    if not quiet:                        # `quiet`: a caller that says the whole move itself (`worker_died`)
        _progress.changed(uid, "waiting", row)
    if not same:
        _wake_changed()                  # what it waits for, and until when, may move the next wake instant
    return True


def resumed(task_id: str, *, followed: bool = False) -> None:
    """The wait is over and the task works again: `running`, nothing to wait for. The question and its id stay on the
    row as the record of what was last asked. `followed`: his yes ran the act and the engine follows its receipt — the
    row runs now (no worker is started for it) and the receipt ends it."""
    uid = str(task_id or "").strip()
    row = _store().task_get(uid) if uid else None
    if row and row.get("state") == "waiting" and row.get("owner"):   # a task of the queue: back to the HEAD of its
        from nucleo import queue                                     # lane — it runs again when its turn comes
        if queue.signal(uid, "follow" if followed else "back", by="owner", **(following() if followed else {})):
            _progress.changed(uid, "resumed", row)
            _wake_changed()
        return
    if row and row.get("state") == "waiting" and row.get("waiting_for"):
        _store().task_patch(uid, state="running", waiting_for="", waiting_since=None, deadline=None)
        _progress.changed(uid, "resumed", row)
        _wake_changed()


def following() -> dict:
    """What a row whose act went says while its receipt is followed — ONE writing, read by `queue.expired` and the boot:
    its phase, and a life as long as the receipt is waited for."""
    from nucleo import queue
    from nucleo.request.send_receipt import LATE_S
    return {"lives_until": time.time() + LATE_S + 60, "phase": queue.FOLLOWING}


def follows(task_id: str) -> None:
    """A RUNNING row whose act went with no question (his yes came with the order): it follows its receipt the same way
    — the same writing as `resumed(followed=True)`."""
    from nucleo import queue
    uid = str(task_id or "").strip()
    if uid and (_store().task_get(uid) or {}).get("state") == queue.RUNNING:
        queue.signal(uid, "progress", by="owner", **following())


def _queue_wait(uid: str, row: dict, wf: str, since: int, until: int, ask_id: str, ask: str, quiet: bool) -> bool:
    from nucleo import queue
    ok = queue.signal(uid, "wait", by="owner", waiting_for=wf, ask_id=ask_id or str(row.get("ask_id") or ""),
                      ask=(ask or str(row.get("ask") or ""))[:600],
                      deadline=until if wf == USER_ANSWER else row.get("deadline"))
    if ok and not quiet:
        _progress.changed(uid, "waiting", row)
    if ok:
        _wake_changed()
    return ok


def _wake_changed() -> None:
    try:
        from nucleo.pulse import wake
        wake.note_changed()
    except Exception as e:  # noqa: BLE001 — the row is written; only the wake report may lag its recheck
        logger.debug(f"ledger: wake note failed: {e!r}")


#: What a task waits for when its worker process DIED before finishing: the pulse resumes it by id (V2-851 §3).
WORKER = "worker"
#: How long a died worker's row waits before the pulse resumes it — a pause, so a process that dies at birth is not
#: relaunched in a tight loop; and how many deaths a row survives (`attempts`): the next one fails it, with its reason.
WORKER_RESUME_AFTER_S, WORKER_DEATHS_RESUMED = 60.0, 1


def worker_died(rec, *, now: float | None = None) -> bool:
    """A worker process that ended WITHOUT finishing (no result) and has a resumable session id is not failed: its row
    WAITS for the worker (`waiting_for=worker`), keeping its phase and progress, with `deadline` = when the pulse
    resumes it. Bounded by `attempts`: past `WORKER_DEATHS_RESUMED` it returns False and the ending fails it.
    True when the row now waits."""
    uid = str(getattr(rec, "uid", "") or "")
    row = _store().task_get(uid) if uid else None
    if not row or not str(row.get("session_id") or getattr(rec, "native_sid", "") or ""):
        return False
    if int(row.get("attempts") or 0) >= WORKER_DEATHS_RESUMED or str(row.get("state") or "") in _store().DONE_STATES:
        return False
    now = time.time() if now is None else now
    beat = {"phase": str(getattr(rec, "phase", "") or row.get("phase") or "")[:160],
            "attempts": int(row.get("attempts") or 0) + 1}
    from nucleo import queue
    if not queue.wrote(uid, "progress", **beat):
        _store().task_patch(uid, phase=beat["phase"], attempts=beat["attempts"])
    if (ok := waiting(uid, WORKER, now=now, quiet=True)) and not queue.wrote(
            uid, "progress", deadline=int(now + WORKER_RESUME_AFTER_S)):
        _store().task_patch(uid, deadline=int(now + WORKER_RESUME_AFTER_S))
    _progress.changed(uid, "worker_died", row)
    return ok


#: What a task waits for when the worker chain is ASLEEP (every provider out of quota): the pulse resumes it by id
#: once the chain's reset has passed — the same wait a died worker leaves, with the reset as its hour.
QUOTA = "quota"


def quota_wait(uid: str, until: float, *, now: float | None = None) -> bool:
    """The chain cannot run row `uid` until `until`: the row WAITS for the quota, `deadline` = when the pulse resumes
    it. Nothing is spent (`attempts`): the task did not fail. True when the row now waits."""
    uid = str(uid or "").strip()
    row = _store().task_get(uid) if uid else None
    if not row or not waiting(uid, QUOTA, now=now, quiet=True):
        return False
    from nucleo import queue
    if not queue.wrote(uid, "progress", deadline=int(until)):
        _store().task_patch(uid, deadline=int(until))
    _progress.changed(uid, "quota_wait", row)
    return True


def worker_resumes_due(now: float | None = None) -> list[dict]:
    """The rows whose worker is due to be resumed now — a died worker's pause is over, or the quota it waited for is
    back by the clock — each moved back to `running` here, ONCE."""
    now = time.time() if now is None else now
    out = []
    for row in _store().tasks_where(states=("waiting",), modes=("now",), visible_only=False, limit=100):
        if row.get("waiting_for") in (WORKER, QUOTA) and now >= int(row.get("deadline") or 0):
            resumed(row["id"])
            out.append(row)
    return out


#: How long a task waits for his answer before the pulse closes it — a RULE (key below) with readers, not a constant:
#: genesis `tasks` gives the default and what refines it by the act the question holds (a scope of the rules table: a
#: message's question goes stale in minutes), and a row of his own at the same scope and key wins (V2-851 §11.1).
ANSWER_WAIT_KEY, ANSWER_WAIT_DAYS = "answer_wait_days", 7.0


def answer_wait_s(now: float | None = None, cls: str = "") -> float:
    """The wait, in seconds, read over the path of the act the question holds (`cls`, its event type: its domain, its
    channel, the act); with none, the global one."""
    try:
        import rules
        days = float(rules.value(rules.path(cls=cls), ANSWER_WAIT_KEY, ANSWER_WAIT_DAYS, now=now))
    except Exception as e:  # noqa: BLE001 — an unreadable rule never ends a wait early: the default stands
        logger.debug(f"ledger: {ANSWER_WAIT_KEY} unreadable ({e}) — {ANSWER_WAIT_DAYS} days")
        days = ANSWER_WAIT_DAYS
    return max(0.0, days) * 86400.0


def expired_waits(now: float | None = None) -> list[dict]:
    """Close every task that waited for his answer past `waiting_since + answer_wait_s()` — `cancelled`, through
    `settle` — and return the rows it closed, so the pulse says each ONE line (V2-851 §11.1: «7 days, then cancel»,
    never silently). The period is read NOW, for the act each question holds: a rule he changes applies to the waits
    already open."""
    from nucleo.circuit import asker
    now = time.time() if now is None else now
    out = []
    for row in _store().tasks_where(states=("waiting",), modes=("now",), visible_only=False, limit=500):
        since = int(row.get("waiting_since") or 0)
        if row.get("waiting_for") != USER_ANSWER or not since:
            continue
        period = answer_wait_s(now, str(asker.artefact(row["id"]).get("event") or ""))
        if now < since + period:
            continue
        waited = f"{period / 86400:g} days" if period >= 86400 else f"{round(period / 60)} minutes"
        paused = __import__("nucleo.workers.ended", fromlist=["x"]).paused(row)    # his pause asked nothing
        _settle(row=row["id"], state="cancelled", now=now, outcome=f"closed: paused for {waited}" if paused else
                f"closed: no answer in {waited}" + (f" to «{row['ask'][:160]}»" if row.get("ask") else ""))
        out.append({**row, "days": round(period / 86400.0, 1), "minutes": round(period / 60.0)})
    return out


# ── his yes, written before its act runs (V2-950 E1) ─────────────────────────────────────────────────────────────
#: His answer was taken and the act it holds may be running: written BEFORE it runs, `answered` after. A cut in between
#: leaves a spent question (a second answer runs nothing), and the boot asks it again — never runs it by deduction.
APPROVED = "approved"


#: An answer whose act was said «under way» before it ended (V2-950 P4): its end is owed ONCE, by the answer door. One
#: lock decides which came first — the turn saying «under way», or the act ending — so the receipt is never lost nor twice.
_UNDER_WAY: dict[str, object] = {}
_ENDED: set[str] = set()
_LOCK = __import__("threading").Lock()


def said_under_way(ask_id: str, owed) -> bool:
    """The turn is about to say the act of `ask_id` is under way: True — its end is owed (`owed`, an async callable that
    leaves the receipt); False — it has already ended, and the turn reads its result instead."""
    with _LOCK:
        if ask_id in _ENDED:
            return False
        _UNDER_WAY[ask_id] = owed
        return True


def ended(ask_id: str):
    """The act of `ask_id` has ended (its result is on the row): what is owed for it, if the turn said «under way»."""
    with _LOCK:
        _ENDED.add(ask_id)
        if len(_ENDED) > 256:
            _ENDED.clear()
            _ENDED.add(ask_id)
        return _UNDER_WAY.pop(ask_id, None)


def mark(uid: str, e: dict, state: str) -> None:
    """His answer on the row: `approved` before its act runs, `answered` after — unless the act asked again (a new one)."""
    from nucleo.circuit import asker
    if state == APPROVED or str(asker.artefact(uid).get("ask_id") or "") == str(e.get("ask_id") or ""):
        e["state"] = state
        asker.keep(uid, e)


def _cut(art: dict, born: float | None) -> bool:
    return born is not None and art.get("state") == APPROVED and art.get("result") is None \
        and float(art.get("answered_at") or 0) < born


def cut_while_running(born: float) -> list[dict]:
    """Rows approved before the boot whose act never said it ran: an inline row moves on to `running` as its act starts,
    so the open questions alone never show it."""
    from nucleo.circuit import asker
    try:
        rows = _store().tasks_where(states=("running",), visible_only=False, limit=50)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"waits: the running rows unread at boot ({e!r})")
        return []
    arts = [(str(r.get("id") or ""), asker.artefact(str(r.get("id") or ""))) for r in rows]
    return [{"task_id": uid, "ask_id": str(art.get("ask_id") or ""), "question": art.get("question")}
            for uid, art in arts if _cut(art, born)]


def again_if_cut(a: dict, art: dict, born: float | None) -> dict:
    """A question whose act was cut while it ran is asked AGAIN as a new question on the same row, through the one asker
    (its own `ask_id`: said by the relay like any open question, noted said when delivered, its own `take`; an answer
    bound to the old id finds it closed). It says it could not be confirmed. Else `a` as it is."""
    if not _cut(art, born):
        return a
    from i18n import langs
    from nucleo.circuit import asker
    from nucleo.runtime_ids import boot_id, next_seq
    q = str(langs.current_language().asked_again_unconfirmed or "{question}").format(
        question=str(art.get("question") or a.get("question") or ""))
    new = f"{a['task_id']}-q{boot_id()}-{next_seq('inline.ask')}"
    entry = {k: v for k, v in art.items() if k not in ("created", "event", "answered_at", "confirmed")}
    entry.update(ask_id=new, corr_id=new, question=q, state="pending", answer="", result=None, said=False)
    got = asker.ask(a["task_id"], entry, bus_id=str(art.get("task_id") or ""))
    return {**a, "ask_id": got or new, "question": q, "shown": True}


def closed(uid: str) -> None:
    """A row that ENDED (`task.ended`) closes the question still open on it: its record never says pending again."""
    from nucleo.circuit import asker
    art = asker.artefact(uid)
    if art.get("ask_id") and art.get("state") in (None, "pending"):
        art["state"] = "closed"
        asker.keep(uid, art)


def parked(uid: str, schedule: dict, now: float = 0.0, **f) -> None:
    """The one writer of a task for later's row (V2-953 #6): born WAITING for its time (`now`), else its clock moved."""
    if not now:
        return _store().task_patch(uid, schedule=schedule)
    _store().task_put({"id": uid, "mode": "scheduled", "state": "waiting", "visible": True, "schedule": schedule, **f})
    _store().task_patch(uid, waiting_for="time", waiting_since=int(now))
