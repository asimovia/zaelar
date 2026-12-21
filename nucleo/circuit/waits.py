"""Durable waits and wake times: the row says what for, since when and until when, so a restart rehydrates a wait instead of burying it. Nothing here ends a task: only `circuit.settle` does, closing its question."""
from __future__ import annotations

import time

from loguru import logger

from nucleo.circuit import progress as _progress


def _store():   # the task table through the ledger (one importer of `memory.tasks_store`); lazy: the ledger loads us
    return __import__("nucleo.circuit.ledger", fromlist=["x"]).store()


def _settle(**kw) -> bool:
    from nucleo import circuit
    return bool(circuit.settle(**kw))


# Only the engine names a wait.
USER_ANSWER = "user_answer"
REPLY = "reply"   # a message really went out and the OTHER PARTY has the next word (an errand, INI-042 #26)

def waiting(task_id: str, waiting_for: str, ask_id: str = "", ask: str = "", *, now: float | None = None,
            quiet: bool = False, cls: str = "", deadline: float | None = None, source: tuple | None = None,
            opening: tuple | None = None) -> bool:
    """The row WAITS, durably. The same question keeps its clock and deadline (a beat never restarts them) and an ended row is never reopened: a late beat must not resurrect it."""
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
    timed = wf == USER_ANSWER or deadline is not None      # a wait with its own hour (a pause, a reset): `deadline`
    until = int(deadline) if deadline is not None else until
    guard = {"_receipt": source} if source else {}
    if opening:
        opening[1]["wait_seconds"] = until - since if deadline is None else None
        guard["_opening"] = (row, *opening)
    if row.get("owner"):                 # a task of the queue (INI-078): it steps aside, and the next of its lane starts
        if same and not opening:
            return True
        return _queue_wait(uid, row, wf, since, until if timed else None, ask_id, ask, quiet, guard)
    moved = _store().task_patch(uid, state="waiting", waiting_for=wf, waiting_since=since, **guard,
                   **({"deadline": until} if timed else {}),
                   **({"ask_id": ask_id} if ask_id else {}), **({"ask": ask[:600]} if ask else {}))
    if guard and not moved:
        return False
    if not quiet:
        _progress.changed(uid, "waiting", row)
    if not same:
        _wake_changed()                  # what it waits for, and until when, may move the next wake instant
    return True


def resumed(task_id: str, *, followed: bool = False, receipt: dict | None = None) -> bool:
    """Keep the question as history. A followed act runs only its receipt watcher."""
    uid = str(task_id or "").strip()
    row = _store().task_get(uid) if uid else None
    if not row or row.get("state") != "waiting":
        return False
    from nucleo.circuit import asker
    guard = {"_receipt": (asker.ASK_SLOT, receipt["ask_id"], receipt["gen"], receipt["rev"])} if receipt else {}
    if row.get("owner"):
        from nucleo import queue
        if not queue.signal(uid, "follow" if followed else "back", by="owner", **guard,
                            **(following() if followed else {})):
            return False
    elif row.get("waiting_for"):
        moved = _store().task_patch(uid, state="running", waiting_for="", waiting_since=None, deadline=None, **guard)
        if guard and not moved:
            return False
    else:
        return False
    _progress.changed(uid, "resumed", row)
    _wake_changed()
    return True


def following() -> dict:
    """The receipt watcher owns this phase and its bounded life across restarts."""
    from nucleo import queue
    from nucleo.request.send_receipt import LATE_S
    return {"lives_until": time.time() + LATE_S + 60, "phase": queue.FOLLOWING}


def follows(task_id: str) -> None:
    """An act authorized at request time follows the same receipt path."""
    from nucleo import queue
    uid = str(task_id or "").strip()
    if uid and (_store().task_get(uid) or {}).get("state") == queue.RUNNING:
        queue.signal(uid, "progress", by="owner", **following())


def _queue_wait(uid: str, row: dict, wf: str, since: int, until: int | None, ask_id: str, ask: str, quiet: bool, guard: dict) -> bool:
    from nucleo import queue
    ok = queue.signal(uid, "wait", by="owner", **guard, _since=since, waiting_for=wf, ask_id=ask_id or str(row.get("ask_id") or ""),
                      ask=(ask or str(row.get("ask") or ""))[:600],
                      deadline=until if until is not None else row.get("deadline"))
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
# A bounded backoff prevents tight restart loops.
WORKER_RESUME_AFTER_S = 60.0


def worker_died(rec, *, now: float | None = None) -> bool:
    """Park a resumable session with its progress until the pulse retries it within the shared budget."""
    uid = str(getattr(rec, "uid", "") or "")
    row = _store().task_get(uid) if uid else None
    if not row or not str(row.get("session_id") or getattr(rec, "native_sid", "") or ""):
        return False
    from nucleo import circuit           # the one cap of a row's relaunches, whatever ended its session
    if int(row.get("attempts") or 0) >= circuit.retries() or str(row.get("state") or "") in _store().DONE_STATES:
        return False
    now = time.time() if now is None else now
    beat = {"phase": str(getattr(rec, "phase", "") or row.get("phase") or "")[:160],
            "attempts": int(row.get("attempts") or 0) + 1}
    from nucleo import queue
    if not queue.wrote(uid, "progress", **beat):
        _store().task_patch(uid, phase=beat["phase"], attempts=beat["attempts"])
    ok = waiting(uid, WORKER, now=now, quiet=True, deadline=now + WORKER_RESUME_AFTER_S)
    _progress.changed(uid, "worker_died", row)
    return ok


QUOTA = "quota"   #: …and when the worker chain is ASLEEP: `deadline` is the reset (`workers/quota_wait.park`)


def worker_resumes_due(now: float | None = None) -> list[dict]:
    """The rows whose died worker, or whose quota, is due now — each moved back to `running` here, ONCE."""
    now = time.time() if now is None else now
    out = []
    for row in _store().tasks_where(states=("waiting",), modes=("now",), visible_only=False, limit=100):
        if row.get("waiting_for") in (WORKER, QUOTA) and now >= int(row.get("deadline") or 0):
            resumed(row["id"])
            out.append(row)
    return out


# Genesis supplies the default. Operator rules also apply to questions already open.
ANSWER_WAIT_KEY, ANSWER_WAIT_DAYS = "answer_wait_days", 7.0


def answer_wait_s(now: float | None = None, cls: str = "") -> float:
    """Read the current rule along the held action path, falling back to the global preference."""
    try:
        import rules
        days = float(rules.value(rules.path(cls=cls), ANSWER_WAIT_KEY, ANSWER_WAIT_DAYS, now=now))
    except Exception as e:  # noqa: BLE001 — an unreadable rule never ends a wait early: the default stands
        logger.debug(f"ledger: {ANSWER_WAIT_KEY} unreadable ({e}) — {ANSWER_WAIT_DAYS} days")
        days = ANSWER_WAIT_DAYS
    return max(0.0, days) * 86400.0


def answer_until(row, art, now):
    """Re-evaluate policy for a live question. An independent deadline can shorten it, never grant permission."""
    since, saved = row.get("waiting_since"), row.get("deadline")
    policy = since + round(answer_wait_s(now, art.get("event") or "")) if since else None
    # Before wait_seconds, asker.ask always opened a generated question with its policy clock.
    legacy = "wait_seconds" not in art and art.get("gen") and art.get("ask_id") == row.get("ask_id")
    explicit = saved if saved and not legacy and (not since or saved - since != art.get("wait_seconds")) else None
    return min((v for v in (policy, explicit, row.get("lives_until") or None) if v is not None), default=None)


def answer_guard(row, art):
    return (art.get("ask_id"), row.get("waiting_since"), row.get("deadline"), row.get("lives_until"), answer_until(row, art, time.time()))


def expired_waits(now: float | None = None) -> list[dict]:
    """Only a committed expiry earns a notice. A replacement or reserved act wins over this sweep."""
    from nucleo.circuit import asker
    now = time.time() if now is None else now
    out = []
    for row in _store().tasks_where(states=("waiting",), modes=("now",), visible_only=False, limit=500):
        since = int(row.get("waiting_since") or 0)
        if row.get("waiting_for") != USER_ANSWER or not since:
            continue
        art = asker.artefact(row["id"])
        if row.get("ask_id") and art.get("ask_id") == row["ask_id"] and (art.get("claim") or {}).get("state") in ("started", "unknown", "done"):
            continue
        if row.get("owner") and row.get("lives_until") and now >= row["lives_until"]:
            continue  # the lifetime sweep owns this ending
        period = answer_until(row, art, now) - since
        if now < since + period:
            continue
        waited = f"{period / 86400:g} days" if period >= 86400 else f"{round(period / 60)} minutes"
        paused = __import__("nucleo.workers.ended", fromlist=["x"]).paused(row)    # his pause asked nothing
        if not _settle(row=row["id"], state="cancelled", now=now, by="pulse", why="paused_closed" if paused else "no_answer",
                       outcome=waited, extra={"_expiry": (row, asker.ASK_SLOT, art.get("gen"), art.get("rev"))}):
            continue
        out.append({**row, "days": round(period / 86400.0, 1), "minutes": round(period / 60.0)})
    return out


# Before dispatch the answer is spent. A missing result never implies permission to replay.
APPROVED = "approved"


#: An answer whose act was said «under way» before it ended (V2-950 P4): its end is owed ONCE, by the answer door. One
#: lock decides which came first — the turn saying «under way», or the act ending — so the receipt is never lost nor twice.
_UNDER_WAY: dict[tuple[str, str], object] = {}
_ENDED: set[tuple[str, str]] = set()
_LOCK = __import__("threading").Lock()


def said_under_way(question: tuple[str, str], owed) -> bool:
    """Register the delivery unless the receipt already arrived."""
    with _LOCK:
        if question in _ENDED:
            return False
        _UNDER_WAY[question] = owed
        return True


def ended(question: tuple[str, str]):
    """The act of `question` has ended (its result is on the row): what is owed for it, if the turn said «under way»."""
    with _LOCK:
        _ENDED.add(question)
        if len(_ENDED) > 256:
            _ENDED.clear()
            _ENDED.add(question)
        return _UNDER_WAY.pop(question, None)


def _cut(art: dict, born: float | None) -> bool:
    return born is not None and art.get("state") == APPROVED and art.get("result") is None \
        and float(art.get("answered_at") or 0) < born


def cut_while_running(born: float) -> list[dict]:
    """Include running inline actions approved before boot that lack a result."""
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
    entry = {k: v for k, v in art.items() if k not in ("created", "event", "answered_at", "confirmed", "told_at")}
    entry.update(ask_id=new, corr_id=new, question=q, state="pending", answer="", result=None, said=False)
    entry["reminder"] = {"enabled": (art.get("reminder") or {}).get("enabled", True), "round": 0}
    got = asker.ask(a["task_id"], entry, bus_id=str(art.get("task_id") or ""))
    return {**a, "ask_id": got or new, "question": q, "shown": True}


def closed(uid: str, outcome: str = "closed") -> None:
    """A row that ENDED (`task.ended`) closes the question still open on it: its record never says pending again."""
    from nucleo.circuit import asker
    art = asker.artefact(uid)
    if art.get("ask_id") and art.get("state") in (None, "pending"):
        from nucleo.circuit import ask_trace
        art.update(state="closed", outcome=outcome)
        asker.keep(uid, art)
        ask_trace.finished(uid, art, outcome)


def parked(uid: str, schedule: dict, now: float = 0.0, **f) -> bool | None:
    """The one writer of a later row (V2-953 #6): born WAITING (`now`), else its clock, end, mode, due moved."""
    if not now:
        return _store().task_patch(uid, schedule=schedule, **f)
    _store().task_put({"id": uid, "mode": "scheduled", "state": "waiting", "visible": True, "schedule": schedule, **f})
    _store().task_patch(uid, waiting_for="time", waiting_since=int(now))
