"""widgets/check/child.py — the half of level 1 that RUNS the widget's python. Never imported by the server:
`widgets/check/data.py` starts it as a child process whose workspace is a temporary folder holding a COPY of
the widget, so what it writes lands in a data container nobody else has.

    python -m widgets.check.child <id> <result.json> [--actions]     what level 1 measures
    python -m widgets.check.child <id> <result.json> --criteria      its acceptance criteria, on a container of their own
    … --sentinel     its declared reads of his data answer the check's sentinel rows (`widgets/check/sentinel.py`)

It writes what it measured to `<result.json>`; deciding what that means is the parent's job.
"""
from __future__ import annotations

import json
import os
import sys
import time

from widgets import host_child


def _timed(fn):
    t0 = time.monotonic()
    out = fn()
    return out, round((time.monotonic() - t0) * 1000)


class _Card:
    """The widget's python as the check calls it: through the door (`widgets/hooks.py`), raises included."""

    def __init__(self, wid: str):
        self.wid = wid

    def view_data(self, q: str = ""):
        from widgets import hooks
        return hooks.call(self.wid, "view_data", q=q, wait=hooks.READ_S, strict=True)

    def apply_action(self, name: str, payload: dict):
        from widgets import hooks
        return hooks.call(self.wid, "apply_action", name, payload, wait=hooks.READ_S, strict=True)


def _view(mod):
    try:
        return mod.view_data(q="")
    except TypeError:
        return mod.view_data()


def _skipped(spec) -> str:
    """Why an action is not run here, or "": one that leaves the machine or starts an output is never run to test."""
    if not isinstance(spec, dict):
        return ""
    effects = set(spec.get("effects") or [])
    if spec.get("consent_class") or "external.send" in effects:
        return "it reaches outside this machine"
    return "it starts an output" if "output.start" in effects else ""


def _action(mod, wid: str, name: str, spec) -> dict:
    """Run one declared action with the payload its manifest shows, then read the end state it declares."""
    from widgets import contract, store
    payload = dict(spec.get("payload") or {}) if isinstance(spec, dict) and isinstance(spec.get("payload"), dict) else {}
    row = {"action": name}
    try:
        with store.mutating(wid):
            payload = contract.action_payload(wid, name, payload)
            res, row["ms"] = _timed(lambda: mod.apply_action(name, payload))
    except Exception as e:  # noqa: BLE001
        return {**row, "problem": f"action `{name}` raised: {type(e).__name__}: {e}"}
    if not isinstance(res, dict):
        return {**row, "problem": f"action `{name}` returned {type(res).__name__}, not a dict"}
    row["ok"], row["returned"] = res.get("ok"), res     # what it answered: read in the report, green too
    if res.get("ok") is True and isinstance(spec, dict) and spec.get("done_when"):
        from nucleo.circuit import verify
        row["end_state"] = verify.check(spec["done_when"])
        if row["end_state"] is False:
            row["problem"] = f"action `{name}` answered ok but its declared end state does not hold"
    return row


#: Said after a row's own name, it makes a value that is NOT that row but shares every word of it — what C-6 was:
#: «la plaza Mayor de Segovia» landed on the stored «plaza Mayor de Cercedilla».
NOT_A_ROW = "zq-not-a-row-7k"


def _ids(value, field: str) -> set[str]:
    """Every value under the id field `field`, at any depth: the row an answer names, never any text it carries."""
    if isinstance(value, dict):
        own = {str(value[field])} if isinstance(value.get(field), (str, int)) else set()
        return own.union(*(_ids(v, field) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_ids(v, field) for v in value)) if value else set()
    return set()


def _open_ref_lands_on_a_row(mod, wid: str, name: str, spec) -> str:
    """INI-083 H5: an action whose `ref` is OPEN takes words the widget resolves itself. Called with a value that is
    not one of its rows — a row's own name plus a word no row has — it must not act on that row: its id must not come
    back. Through the door, as the engine calls it (`refs.resolve`, then the action). "" when it holds."""
    from widgets import hooks, refs
    declared = refs.spec_of(spec)
    if not declared["open"] or _skipped(spec) or not hooks.has(wid, "ref_index"):
        return ""
    rows = [r for r in (hooks.call(wid, "ref_index", wait=hooks.READ_S) or [])
            if isinstance(r, dict) and r.get("id") and r.get("label") and r.get("field") == declared["key"]]
    if not rows:
        return ""
    row, example = rows[0], spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
    value = f"{row['label']} {NOT_A_ROW}"
    got = refs.resolve(wid, name, value, {**example, declared["key"]: value})
    if not got.ok:
        return ""                                         # refused or asked: it did not land anywhere
    returned = _action(mod, wid, name, {"payload": got.payload}).get("returned")
    if str(row["id"]) in _ids(got.payload, declared["key"]) | _ids(returned, declared["key"]):
        return (f"action `{name}`: «{value}» is not a row, and it acted on the row «{row['label']}» — an open `ref` "
                f"hands the widget words; it resolves them itself, never onto a row that only shares them")
    return ""


def measure(wid: str, actions: bool) -> dict:
    import py_compile
    from widgets import hooks, paths
    folder = paths.dir_for(wid)                       # also puts the copy first on the `widgets` import path
    out: dict = {"problems": [], "actions": [], "skipped": []}
    try:
        py_compile.compile(f"{folder}/data.py", doraise=True)
        problem = hooks.loads(wid)
    except Exception as e:  # noqa: BLE001
        problem = f"{type(e).__name__}: {e}"
    if problem:
        out["problems"].append(f"data.py does not load: {problem}")
        return out
    mod = _Card(wid)
    if not hooks.has(wid, "view_data"):
        out["view"] = None
        return out
    try:
        view, ms = _timed(lambda: _view(mod))
    except Exception as e:  # noqa: BLE001
        out["problems"].append(f"view_data() raised at runtime: {type(e).__name__}: {e}")
        return out
    if not isinstance(view, dict):
        out["problems"].append(f"view_data() returned {type(view).__name__}, not dict")
        return out
    from widgets.check import golden
    as_json = json.dumps(view, default=str)
    out["view"] = {"ms": ms, "bytes": len(as_json), "shape": golden.shape(view), "value": json.loads(as_json)}
    man = json.load(open(f"{folder}/manifest.json", encoding="utf-8"))
    for name, spec in (man.get("actions") or {}).items() if actions and hooks.has(wid, "apply_action") else []:
        why = _skipped(spec)
        if why:
            out["skipped"].append(f"action `{name}`: {why}")
            continue
        row = _action(mod, wid, name, spec)
        out["actions"].append(row)
        if row.get("problem"):
            out["problems"].append(row["problem"])
    for name, spec in (man.get("actions") or {}).items() if actions else []:
        if (problem := _open_ref_lands_on_a_row(mod, wid, name, spec)):
            out["problems"].append(problem)
    host_child.close_network()
    try:
        offline, ms = _timed(lambda: _view(mod))
        out["offline"] = {"ms": ms, "dict": isinstance(offline, dict)}
    except Exception as e:  # noqa: BLE001
        out["problems"].append(f"view_data() raised with the network closed: {type(e).__name__}: {e}")
    return out


def _criterion(mod, wid: str, check: dict) -> dict:
    """One criterion's check, as far as python can take it: its action, then the view field it names. A check on
    what is PAINTED hands back the view to paint. Whatever it ends on, a criterion that ran an action says what that
    action RETURNED (`ran`)."""
    from nucleo import truth
    from nucleo.circuit import verify
    ran: dict = {}
    if check.get("action"):
        row = _action(mod, wid, str(check["action"]), {"payload": check.get("payload")})
        ran = {"returned": row.get("returned")}
        if row.get("problem") or row.get("ok") is False:
            return {"status": "unmet", "evidence": row.get("problem") or f"action `{check['action']}` refused", **ran}
    if "painted" in check or "state" in check:
        return {"view": json.loads(json.dumps(_view(mod), default=str)), **ran}
    if "field" not in check:
        return {"status": "met", "evidence": f"action `{check.get('action')}` answered ok", **ran}
    clause = {"widget": wid, **{k: check[k] for k in ("field", "is", "has", "expect", "absent_is") if k in check}}
    now = truth.widget_field(wid, str(check["field"]))
    # Scalar checks fold human text. A stored record must distinguish false from zero and keep spelling and scale.
    if isinstance(check.get("is"), (dict, list)):
        held = json.dumps(now, sort_keys=True, allow_nan=False) == json.dumps(check["is"], sort_keys=True, allow_nan=False)
    else:
        held = verify.check(clause)
    return {"status": "unchecked" if held is None else ("met" if held else "unmet"),
            "evidence": f"{check['field']} = {json.dumps(now, default=str)[:160]}", **ran}


class _OutOfTime(BaseException):
    """A BaseException: a widget's own `except Exception` around a slow call never turns its timeout into «unmet»."""


def _bounded(fn, seconds: int):
    """`fn()` within `seconds` of this process's time, or `_OutOfTime` (INI-083 N5: one slow live source never
    takes the other criteria with it). Where there is no alarm (no `SIGALRM`, or not the main thread) it runs
    unbounded and the parent's total ceiling (`budgets.ACCEPT_SECONDS`) still holds."""
    import signal
    import threading
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        return fn()

    def out(*_a):
        raise _OutOfTime()
    before = signal.signal(signal.SIGALRM, out)
    signal.alarm(int(seconds))
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


def criteria(wid: str, result: str = "") -> dict:
    """Every criterion of the copy's `acceptance.json`, in order, on one container; the `offline` ones last. Each
    within `budgets.CRITERION_SECONDS` (past it: unchecked, named); the answer so far is written to `result` after
    each one, so the parent's total ceiling (`budgets.ACCEPT_SECONDS`) keeps what was measured."""
    from widgets.check import budgets
    from widgets import acceptance, paths
    folder = paths.dir_for(wid)
    mod = _Card(wid) if os.path.isfile(f"{folder}/data.py") else None
    todo = list(enumerate(acceptance.read(folder)))
    out: dict = {}
    for offline in (False, True):
        if offline:
            host_child.close_network()
        for n, c in todo:
            check = c.get("check") or {}
            if bool(check.get("offline")) != offline:
                continue
            try:
                out[str(n)] = _bounded(lambda: _criterion(mod, wid, check), budgets.CRITERION_SECONDS) if mod else {"view": {}}
            except _OutOfTime:
                out[str(n)] = {"status": "unchecked",
                               "evidence": f"its check ran out of its {budgets.CRITERION_SECONDS} s"}
            except Exception as e:  # noqa: BLE001
                out[str(n)] = {"status": "unmet", "evidence": f"raised: {type(e).__name__}: {e}"[:200]}
            if result:                                   # whole or absent: the parent may stop it at any moment
                with open(result + ".part", "w", encoding="utf-8") as fh:
                    json.dump({"criteria": out}, fh, default=str)
                os.replace(result + ".part", result)
    return {"criteria": out}


if __name__ == "__main__":
    from loguru import logger
    logger.remove()
    from widgets import hooks
    hooks.run_here()                                   # this child IS the widget's process: its hooks run here
    from widgets import budget
    if budget.binds(sys.argv[1]):                      # made for the user: the engine refused as the host refuses it
        host_child.refuse_engine_to(sys.argv[1])
    from widgets.check import budgets
    host_child.cap_memory(budgets.CHILD_MEMORY_BYTES)
    if "--sentinel" in sys.argv:
        from widgets import access
        from widgets.check import sentinel
        access.SOURCE = sentinel.Source
    got = criteria(sys.argv[1], sys.argv[2]) if "--criteria" in sys.argv else measure(sys.argv[1], "--actions" in sys.argv)
    json.dump(got, open(sys.argv[2], "w", encoding="utf-8"), default=str)
