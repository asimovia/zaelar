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
    """A DRAFT says what it reaches: `uses` is there (empty when it reaches nothing), and a `data.py` that brings a
    network module names its hosts."""
    import ast
    man = access._manifest(folder)
    if not isinstance(man.get("uses"), list):
        return "manifest has no `uses`: declare what the widget reaches (an empty list when it reaches nothing)"
    data = os.path.join(folder, "data.py")
    if access.hosts(man) or not os.path.isfile(data):
        return None
    with open(data, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    tops = {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    tops |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    net = sorted(tops & set("urllib http socket ssl ftplib smtplib".split()))
    return f"data.py imports {net[0]} but uses declares no host: add net:<host> for each one it calls" if net else None


def run(folder: str, wid: str, seen: dict) -> dict:
    bad = validator.static_problem(folder, wid) or _screens(folder) or acceptance.problem(folder)
    files, size = code_size(folder)
    problems = [bad] if bad else []
    if not paths.is_repo_source(folder):
        if not bad and (reach := _reach(folder)):
            problems.append(reach)
        if files > budgets.CODE_FILES:
            problems.append(f"the folder holds {files} files; a widget is at most {budgets.CODE_FILES}")
        if size > budgets.CODE_BYTES:
            problems.append(f"the folder weighs {size} bytes; a widget is at most {budgets.CODE_BYTES}")
    return level(0, "static", problems, evidence={"files": files, "bytes": size})
