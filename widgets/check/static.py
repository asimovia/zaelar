"""widgets/check/static.py — level 0: the contract, read off the files. Nothing of the folder runs here."""
from __future__ import annotations

import json
import os

from widgets import acceptance, access, paths, screen_policy, validator
from widgets.check import budgets, level


def code_size(folder: str) -> tuple[int, int]:
    """(files, bytes) of the folder's own files — caches and hidden files are not its code."""
    files = size = 0
    for base, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for name in names:
            if not name.startswith("."):
                files += 1
                size += os.path.getsize(os.path.join(base, name))
    return files, size


def _screens(folder: str) -> str | None:
    try:
        man = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return f"manifest unreadable: {e}"
    return screen_policy.problem(man, required=True)


def _reach(folder: str) -> str | None:
    """A DRAFT says what it reaches: `uses` is there (empty when it reaches nothing), and its Python reaches the
    network only through its door (`access.of(<id>).fetch`), never by a module of its own."""
    man = access._manifest(folder)
    if not isinstance(man.get("uses"), list):
        return "manifest has no `uses`: declare what the widget reaches (an empty list when it reaches nothing)"
    for base, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for name in sorted(n for n in names if n.endswith(".py")):
            with open(os.path.join(base, name), encoding="utf-8") as fh:
                direct = access.direct_network(fh.read())
            if direct:
                return (f"{name} brings `{direct}`: a widget runs nothing outside its door — the network is "
                        f"`access.of(\"<id>\").fetch(url)`, on a host declared as net:<host> in uses")
    return None


def _rows(folder: str, wid: str) -> str | None:
    """The row contract (`widgets/check/ids.py`, V2-965): a row is named by its collection's id, a place is the screen's
    alias. A draft may keep only what the shipped widget of its id still carries; anything else is refused here."""
    from widgets.check import ids
    bad = ids.new_in(folder, wid)
    return "; ".join(p["say"] for p in bad) if bad else None


def run(folder: str, wid: str, seen: dict) -> dict:
    bad = validator.static_problem(folder, wid) or _screens(folder) or acceptance.problem(folder)
    files, size = code_size(folder)
    problems = [bad] if bad else []
    if not paths.is_repo_source(folder):
        if not bad and (reach := _reach(folder) or _rows(folder, wid)):
            problems.append(reach)
        if files > budgets.CODE_FILES:
            problems.append(f"the folder holds {files} files; a widget is at most {budgets.CODE_FILES}")
        if size > budgets.CODE_BYTES:
            problems.append(f"the folder weighs {size} bytes; a widget is at most {budgets.CODE_BYTES}")
    return level(0, "static", problems, evidence={"files": files, "bytes": size})
