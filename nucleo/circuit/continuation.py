"""Every relaunch enters through ledger.opened and spec.born with the same task_uid.
Restore its goal, action identity and retry budget together. An inherited sheet already meeting
a new task's goal is not evidence that the new task ran (mark_met_at_birth).
"""
from __future__ import annotations

import copy
import json
import time

from loguru import logger


def continues(rec, ctx: dict | None) -> bool:
    uid = str(getattr(rec, "uid", "") or "")
    return bool(uid) and str((ctx or {}).get("task_uid") or "") == uid


def _row_entry(rec, uid: str) -> dict | None:
    """The live entry this process still holds (its `tries` are the ones `close` counts), else the row's, restored."""
    from nucleo.circuit import spec as _spec
    e = next((x for x in _spec._OPEN if x.get("task_id") == uid and _spec._is_started(x)), None)
    if e is not None:
        return e
    row = _spec.of_task(uid)
    if not isinstance(row, dict) or not (row.get("done_when") or row.get("unverifiable")):
        return None
    e = {**row, "id": f"r{int(time.time() * 1000) % 10_000_000}", "task_id": uid,
         "trace": str(getattr(rec, "trace_id", "") or ""), "born": time.time()}
    if not e.get("unverifiable"):
        e["status"] = "started"                      # the commission goes on: its end state is owed again
        _spec._OPEN.append(e)
        del _spec._OPEN[:-_spec._MAX]
    return e


def takes_over(rec, ctx: dict | None) -> bool:
    """Never re-infer on resume. Only open a goal the caller supplied if the row still has none."""
    if not continues(rec, ctx):
        return False
    from nucleo.circuit import spec as _spec
    uid = str(getattr(rec, "uid", "") or "")
    e = _row_entry(rec, uid)
    if e is None:
        return not getattr(rec, "done_when", None)
    try:
        if e.get("unverifiable"):
            rec.spec_unverifiable = True
        else:
            rec.done_when = copy.deepcopy(e.get("done_when") or {})
            _spec._schedule(_spec._tell_worker(rec, e))
    except Exception as ex:  # noqa: BLE001
        logger.debug(f"spec: continuation of {uid} not handed over: {ex!r}")
    return True


def mark_met_at_birth(e: dict | None, rec, ctx: dict | None) -> None:
    """Ignore pre-existing results on a borrowed sheet. Own idempotent writes and absorbed rows still count."""
    if not e or not e.get("task_id") or e.get("existing"):
        return
    sheet = str((ctx or {}).get("sheet") or getattr(rec, "sheet", "") or "").strip()
    if not sheet or sheet == e["task_id"] or f"::{sheet}" not in json.dumps(e.get("done_when"), default=str):
        return
    from nucleo.circuit import spec as _spec
    from nucleo.circuit import verify as _verify
    try:
        if _verify.check(e.get("done_when")) is True:
            e["met_at_birth"] = True
            _spec.persist(e["task_id"], e)
            _spec._emit("🫥 spec: ya se cumplía al nacer, en una hoja heredada — no atestigua este encargo", e,
                        sheet=sheet)
    except Exception as ex:  # noqa: BLE001
        logger.debug(f"spec: met-at-birth check of {e.get('task_id')} skipped: {ex!r}")


def met_at_birth(rec) -> bool:
    """`verdict_of`'s reading: the record's commission was born with its end state already true."""
    from nucleo import circuit as _circuit
    from nucleo.circuit import spec as _spec
    try:
        e = _circuit._entry_for(rec) or _spec.of_task(str(getattr(rec, "uid", "") or "")) or {}
    except Exception as ex:  # noqa: BLE001
        return bool(logger.debug(f"circuit: met-at-birth unreadable: {ex!r}"))
    return bool(e.get("met_at_birth"))
