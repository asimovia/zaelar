"""The pulse's sweep of the queue: what ends an open row that nobody ends (V2-941 plan v2, Q1).

Two readings, one sweep, one writer of the ending (`circuit.settle`, whose `task.ended` cleans what the row left):
  · its LIFE ran out — `lives_until` past, on a pending or waiting row, one whose receipt is followed, or a running row
    of a lane no session beats (`manager`: if the conversation never closes its order, a crash) — a running row of a
    carried lane lives by its beat: `cancelled`, with its owner's `ON_EXPIRY` line;
  · its CARRIER is gone — a row of a lane a live session carries (`CARRIED`), running or pending, that no session holds
    and no owner waits a turn for, with no sign of life (its beat `heartbeat_at`, its start, its birth, this process's
    boot) within `orphan_after_s`: an ORPHAN. Said once (`queue/orphaned`); ended only while the rule `orphans_end`
    says so — off for its first release, which only logs, then the flag goes. An orphan that did its job before its
    carrier died is judged by its end state first (`ledger.settle_unclaimed`), so a sent message is not a failure.
The pulse says the line each end owes (`pulse/workers.lives_over`). Nothing else here: no new state, no new table."""
from __future__ import annotations

import time

from loguru import logger

from nucleo import queue as _q

#: the lanes a live session carries (`nucleo/dispatch`): a row of them has a carrier to look for
CARRIED = ("worker",)
#: how long a row nobody carries may go without a sign of life before it is an orphan (a rule: genesis `tasks`)
ORPHAN_KEY, ORPHAN_S = "orphan_after_s", 120.0
#: whether the sweep ENDS an orphan or only says it (Q1 ships it off for one release; then the flag is removed)
ORPHANS_END = "orphans_end"
#: the mark an ended orphan carries back to the pulse, and what its row says it ended with
ORPHANED, ORPHAN_OUTCOME = "orphaned", "ended: nothing was carrying it any more"
#: a row's last sign is never older than this process: a restart's relaunch has its whole budget
_BORN = time.time()
#: the orphans already said, so each is said once per process
_said: set[str] = set()
#: row → his newest waiting line it was brought back for: once per line, never a second relaunch for the same words
_brought: dict[str, float] = {}


def lives_for(words: str, now: float | None = None) -> int | None:
    """When an open task stops living if his order bounds it («within 3 hours»), else None (its owner may set it)."""
    from nucleo.errands import window_from
    span = window_from(str(words or ""), 0.0)
    return int((time.time() if now is None else now) + span) if span > 0 else None


def expired(now: float | None = None, carried: set | None = None) -> list[dict]:
    """End every open row whose life ran out, and — given the ids the live sessions carry — every orphan the rule lets
    end. Returns the rows that ended; an orphan is marked `ORPHANED`."""
    now = time.time() if now is None else now
    out = [r for owner, lane in _q.view().items()
           for r in lane[_q.PENDING] + lane[_q.WAITING] + [r for r in lane[_q.RUNNING] if r.get("phase") == _q.FOLLOWING
                                                           or owner not in CARRIED]
           if r.get("lives_until") and now >= float(r["lives_until"]) and _ends(
               r, "cancelled", (r.get("progress") or {}).get(_q.ON_EXPIRY) or "expired: its time ran out")]
    return out + (orphans(now, carried) if carried is not None else [])


def _ends(row: dict, state: str, outcome: str) -> bool:
    from nucleo import circuit
    circuit.settle(row=str(row["id"]), state=state, outcome=outcome)
    return (_q._store().task_get(str(row["id"])) or {}).get("state") in _q.ARCHIVED


def orphans(now: float, carried: set) -> list[dict]:
    """Say each row nobody carries (once), and end it when `orphans_end` holds. Returns the ones that ended."""
    budget, ends = float(_q.rule(ORPHAN_KEY, ORPHAN_S)), _q.rule(ORPHANS_END, False) in (True, 1, "true")
    out, view = [], _q.view()
    for r in (r for lane in CARRIED for r in view[lane][_q.RUNNING] + view[lane][_q.PENDING]):
        tid, last = str(r["id"]), _last_sign(r)
        if carries(r, carried, now, budget):
            continue
        if bring_back(r, carried, now, budget):   # his words wait on it: it comes back for them, flag or no flag —
            continue                              # resumed now, never also said an orphan and ended in the same pass
        if tid not in _said:
            _said.add(tid)
            logger.info(f"queue: #{r.get('num')} {tid} has no carrier for {int(now - last)}s ({'ends' if ends else 'said'})")
            _q._say(ORPHANED, r, "pulse", state=str(r.get("state") or ""), silent_s=int(now - last), ends=ends)
        if ends:
            from nucleo.circuit import ledger
            ledger.settle_unclaimed(tid, ORPHAN_OUTCOME, now)
            row = _q._store().task_get(tid) or {}
            if row.get("state") in _q.ARCHIVED:
                out.append({**row, ORPHANED: True})
    return out


def _last_sign(r: dict) -> float:
    return max([_BORN] + [float(r.get(k) or 0) for k in ("heartbeat_at", "started_at", "created_at")])


def carries(r: dict, carried: set, now: float | None = None, budget: float | None = None) -> bool:
    """Does something carry this row — a session holds it, an owner waits its turn, its receipt is followed, or it
    showed a sign of life (or this process booted) within the budget? The ONE reading of a carrier: the sweep's orphans
    and his words to a row (`dispatch.control.to_row`) both ask it."""
    from nucleo.queue import lanes
    now = time.time() if now is None else now
    budget = float(_q.rule(ORPHAN_KEY, ORPHAN_S)) if budget is None else budget
    tid = str(r.get("id") or "")
    return (r.get("phase") == _q.FOLLOWING or tid in carried or lanes.waiting(tid) or now - _last_sign(r) < budget)


def bring_back(r: dict, carried: set, now: float | None = None, budget: float | None = None) -> bool:
    """HIS words wait on a row nothing carries: it is resumed by id (`resume_soon`, the died-worker path — one
    relauncher), once per line. The one rule `dispatch.control.to_row` applies at once and the sweep applies late, for
    words written inside the carrier's grace. Only a running or pending row of a lane a session carries comes back: a
    waiting one is resumed by what it waits for, and reads them then. True when it was."""
    tid = str(r.get("id") or "")
    if r.get("owner") not in CARRIED or r.get("state") not in (_q.RUNNING, _q.PENDING) or carries(r, carried, now, budget):
        return False
    from nucleo.queue import handoff
    if handoff.recover(r, time.time() if now is None else now, ORPHAN_S if budget is None else budget):
        return True
    from nucleo.workers import task_record
    line = task_record.waiting_his(tid, now=now)
    if not line or _brought.get(tid) == line:
        return False
    _brought[tid] = line
    from nucleo.cli import worker_api_resume
    return bool(worker_api_resume.resume_soon(tid, {}, src="his_words"))


def next_expiry(now: float | None = None) -> float | None:
    """The next instant an open task stops living, ahead of `now` (the pulse wakes for it), or None."""
    now = now or time.time()
    ahead = [float(r["lives_until"]) for lane in _q.view().values() for r in lane[_q.PENDING] + lane[_q.WAITING]
             if r.get("lives_until") and float(r["lives_until"]) > now]
    return min(ahead) if ahead else None
