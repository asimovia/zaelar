"""widgets/check/static.py — level 0: the contract, read off the files. Nothing of the folder runs here."""
from __future__ import annotations

import json
import os

from widgets import acceptance, paths, screen_policy, validator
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


def run(folder: str, wid: str, seen: dict) -> dict:
    bad = validator.static_problem(folder, wid) or _screens(folder) or acceptance.problem(folder)
    files, size = code_size(folder)
    problems = [bad] if bad else []
    if not paths.is_repo_source(folder):
        if files > budgets.CODE_FILES:
            problems.append(f"the folder holds {files} files; a widget is at most {budgets.CODE_FILES}")
        if size > budgets.CODE_BYTES:
            problems.append(f"the folder weighs {size} bytes; a widget is at most {budgets.CODE_BYTES}")
    return level(0, "static", problems, evidence={"files": files, "bytes": size})
