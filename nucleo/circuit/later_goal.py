"""nucleo/circuit/later_goal.py — one run of a `goal` timed row: a worker re-briefed from the row (INI-090 S1 F2).

A `goal` row is fresh work at each of its times (read a price, search, check something): every run is a worker on the
`scheduled_run` playbook, a child of the row, one at a time (a run while the last one's worker is alive is skipped and
counted), its first run at the row's creation when it repeats. A run that cannot start is said to him with the reason.
"""
from __future__ import annotations

from loguru import logger

from nucleo.circuit import later as _l
from nucleo.circuit import later_fire as _f


def run_goal(uid: str, row: dict, art: dict, now: float, *, first: bool = False) -> dict:
    """One run of a `goal` row (INI-090 S1 F2): single-flight — while the worker of its last run is still alive this
    run is SKIPPED and counted, never a second worker; else a worker on the `scheduled_run` playbook, a child of the
    row. A worker that cannot start is said to him with the reason (one notice), never silence. `first`: the run at
    its creation, which takes no clock and moves no state."""
    from nucleo.circuit import ledger
    prev = str((art.get("runs") or {}).get("worker") or "")
    if prev and str((_f._ts().task_get(prev) or {}).get("state") or "") not in (*_f._ts().DONE_STATES, ""):
        return _f.rest(uid, row, art, now, ok=False, result="", why="skipped_running", first=first,
                    runs={"skipped": int((art.get("runs") or {}).get("skipped") or 0) + 1})
    tid = _brief_worker(uid, row, art)
    if not tid:
        _f._push(uid, _l._say().later_goal_not_run.format(what=str(row.get("title") or ""),
                                                       why=_l._say().later_why_not_started))
    return _f.rest(uid, row, art, now, ok=bool(tid), result="", why="" if tid else "worker_not_started", first=first,
                runs={"worker": ledger.task_uid(tid)} if tid else {})


def _brief_worker(uid: str, row: dict, art: dict) -> int:
    """Start the run's worker: its request is the row's goal, its brief names the run (which, how often, the last
    result), its playbook is `scheduled_run` and its parent is the row. The worker's task id, 0 if refused."""
    from nucleo.acts import errand
    from nucleo.workers.prompts import playbook
    runs = art.get("runs") or {}
    goal = str(art.get("goal") or row.get("goal") or row.get("title") or "")
    run = (f"[SCHEDULED RUN {int(runs.get('fire_count') or 0) + 1} · {art.get('display') or art.get('when') or ''}"
           f"{' · last: ' + str(runs.get('last_result'))[:200] if runs.get('last_result') else ''}]")
    try:
        return int(errand.escalate_to_slowbrain(f"{goal}\n{run}", context={
            "src": "scheduled", "kind": "generic", "playbook": playbook.SCHEDULED_RUN, "parent_task_uid": uid,
            "surface": str(row.get("surface") or ""), "origin": "cron"}) or 0)
    except Exception as e:  # noqa: BLE001 — not started: said to him by the caller, never silence
        logger.warning(f"later: the run of {uid} could not start its worker ({e!r})")
        return 0
