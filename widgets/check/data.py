"""widgets/check/data.py — level 1: what the widget's python DOES. `view_data()` answers a dict inside its
budget, every declared action runs with the payload its manifest shows and leaves the end state it declares,
the shape did not move against `golden.json`, and with the network closed it still answers.

None of it runs in this process: a child (`widgets/check/child.py`) gets a temporary workspace holding a copy
of the folder, an environment without the engine's variables, a time limit and a memory cap.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

from widgets import paths, validator
from widgets.check import budgets, golden, level

_ENGINE = os.path.dirname(paths.BUILTIN_ROOT)


def _env(workspace: str) -> dict:
    """The child's whole environment: where to find python and a locale, and its own workspace. Nothing else
    of this process — a credential in the engine's environment never reaches the code being checked."""
    kept = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "TMPDIR")
    env = {k: os.environ[k] for k in kept if k in os.environ}
    return {**env, "ZAELAR_WORKSPACE": workspace, "HOME": workspace, "PYTHONDONTWRITEBYTECODE": "1"}


def _drives_a_connector(folder: str, wid: str) -> bool:
    try:
        man = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except Exception:  # noqa: BLE001
        man = {}
    from widgets import access
    return (paths.is_repo_source(folder) and bool(access.engine_modules(man))) or (man.get("kind") or "passive") == "backed"


def measure(folder: str, wid: str, actions: bool = False, criteria: bool = False) -> tuple[dict, str]:
    """(what the child measured, why it could not) — one of the two is empty. A generated widget's reads of his data
    answer the check's sentinel rows (`sentinel.py`)."""
    with tempfile.TemporaryDirectory(prefix="widget-check-") as tmp:
        copy = os.path.join(tmp, "widgets", wid)
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("__pycache__", ".*"))
        open(os.path.join(copy, "__init__.py"), "a").close()      # the import shadow needs a regular package
        result = os.path.join(tmp, "result.json")
        flags = (["--actions"] if actions else []) + (["--criteria"] if criteria else []) + \
            ([] if paths.is_repo_source(folder) else ["--sentinel"])
        cmd = [sys.executable, "-m", "widgets.check.child", wid, result] + flags
        ceiling = budgets.ACCEPT_SECONDS if criteria else budgets.CHILD_SECONDS
        try:
            r = subprocess.run(cmd, cwd=_ENGINE, env=_env(tmp), capture_output=True, text=True, timeout=ceiling)
        except subprocess.TimeoutExpired:
            if criteria and os.path.isfile(result):         # what it measured before the ceiling stands; the rest is named
                got = json.load(open(result, encoding="utf-8"))
                return {**got, "cut": f"the check's total of {ceiling} s ran out before it"}, ""
            return {}, f"its python did not finish in {ceiling} s"
        if not os.path.isfile(result):
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or ["no output"]
            return {}, f"its python ended without an answer (exit {r.returncode}): {tail[0][:200]}"
        return json.load(open(result, encoding="utf-8")), ""


def _over_budget(got: dict) -> list[str]:
    view, offline, out = got.get("view") or {}, got.get("offline") or {}, []
    if view.get("bytes", 0) > budgets.VIEW_BYTES:
        out.append(f"view_data() answers {view['bytes']} bytes; the limit is {budgets.VIEW_BYTES}")
    if offline.get("ms", 0) > budgets.VIEW_MS_OFFLINE:
        out.append(f"view_data() took {offline['ms']} ms with the network closed; the limit is {budgets.VIEW_MS_OFFLINE}")
    slow = [("view_data()", view.get("ms", 0))] + [(f"action `{a['action']}`", a.get("ms", 0)) for a in got.get("actions") or []]
    return out + [f"{what} took {ms} ms; it must end within {budgets.CALL_SECONDS} s"
                  for what, ms in slow if ms > budgets.CALL_SECONDS * 1000]


def _his_data_unread(folder: str, got: dict) -> list[str]:
    """A generated widget that declares a read of his data shows what it READ: the sentinel rows the check handed
    it reach its view or what an action returns. Not reached: what it shows of him is a copy, or nothing."""
    from widgets import access
    from widgets.check import sentinel
    try:
        reads = access.personal(json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8")))
    except (OSError, ValueError):
        reads = []                                   # an unreadable manifest is level 0's to say
    if not reads or paths.is_repo_source(folder) or sentinel.reached(*(got.get("returned") or {}).values()):
        return []
    return [f"it declares {', '.join(reads)}, but nothing it read reaches its view or what its actions return: the "
            f"check handed it rows that carry «{sentinel.MARK}». What it shows of him comes from that read, never "
            "from a copy in its files"]


def run(folder: str, wid: str, seen: dict) -> dict:
    if not os.path.isfile(os.path.join(folder, "data.py")):
        return level(1, "data", evidence={"note": "no data.py (a widget of client code only)"})
    connector = _drives_a_connector(folder, wid)
    got, why = measure(folder, wid, actions=not connector)
    if why:
        return level(1, "data", [why])
    seen["view"] = (got.get("view") or {}).pop("value", None)     # what it answered: for the levels that paint it
    got["returned"] = {"view_data()": seen["view"], **{f"action `{a['action']}`": a.pop("returned", None)
                                                        for a in got.get("actions") or [] if "returned" in a}}
    problems = list(got.get("problems") or [])
    unchecked = list(got.get("skipped") or []) + (["its actions drive a connector; none was run"] if connector else [])
    if not paths.is_repo_source(folder):
        problems += _over_budget(got)
    problems += _his_data_unread(folder, got)
    if (got.get("offline") or {}).get("dict") is False:
        problems.append("view_data() does not answer a dict with the network closed")
    shape = (got.get("view") or {}).get("shape")
    if shape is not None:
        try:
            recorded = golden.read(folder)
        except Exception as e:  # noqa: BLE001
            recorded, problems = None, problems + [f"golden.json unreadable: {e}"]
        if recorded and (moved := golden.drift(recorded, shape)):
            problems.append(moved)
    return level(1, "data", problems, unchecked=unchecked, evidence=got)
