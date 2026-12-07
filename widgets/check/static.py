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


def _refs(folder: str) -> str | None:
    """A DRAFT's `ref` says what its key takes (INI-083 H5): a closed `ref` names one of the rows the widget publishes
    (`ref_index` in `data.py`), so a closed `ref` with no rows published could never be a row. A key that also takes
    words the widget resolves itself (an address, a query) is declared `open`."""
    import ast

    from widgets import refs
    man = access._manifest(folder)
    try:
        tree = ast.parse(open(os.path.join(folder, "data.py"), encoding="utf-8").read())
        publishes = any(isinstance(n, ast.FunctionDef) and n.name == "ref_index" for n in tree.body)
    except (OSError, SyntaxError):
        publishes = False
    for name, spec in (man.get("actions") or {}).items():
        declared = refs.spec_of(spec)
        if declared["key"] and not declared["open"] and not publishes:
            return (f"action `{name}` declares a closed `ref` (`{declared['key']}`) but data.py publishes no rows "
                    f"(`ref_index`): publish the rows it names, or declare it {{\"key\": \"{declared['key']}\", "
                    f"\"open\": true}} when it takes words the widget resolves itself")
    return None


def run(folder: str, wid: str, seen: dict) -> dict:
    bad = validator.static_problem(folder, wid) or _screens(folder) or acceptance.problem(folder)
    files, size = code_size(folder)
    problems = [bad] if bad else []
    if not paths.is_repo_source(folder):
        if not bad and (reach := _reach(folder) or _refs(folder)):
            problems.append(reach)
        if files > budgets.CODE_FILES:
            problems.append(f"the folder holds {files} files; a widget is at most {budgets.CODE_FILES}")
        if size > budgets.CODE_BYTES:
            problems.append(f"the folder weighs {size} bytes; a widget is at most {budgets.CODE_BYTES}")
    return level(0, "static", problems, evidence={"files": files, "bytes": size})
