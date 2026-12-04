"""widgets/check/syntax.py — level 2: every client module of the folder parses as an ES module."""
from __future__ import annotations

import os
import shutil
import subprocess

from widgets import paths
from widgets.check import level


def problem(folder: str) -> tuple[bool, str]:
    """(ok, detail) over `widget.js` and its `js/` modules. No node on this machine is said, not failed."""
    node = shutil.which("node")
    if not node:
        return True, "skipped (no node)"
    for js in paths.client_files(folder):
        try:
            src = open(js, encoding="utf-8").read()
            r = subprocess.run([node, "--input-type=module", "--check", "-"], input=src,
                               capture_output=True, text=True, timeout=15)
        except Exception as e:  # noqa: BLE001
            return False, f"node check failed to run: {e}"
        if r.returncode != 0:
            return False, f"{os.path.basename(js)}: " + (r.stderr or "syntax error").strip().splitlines()[-1][:160]
    return True, "parses as ES module"


def run(folder: str, wid: str, seen: dict) -> dict:
    ok, detail = problem(folder)
    if not ok:
        return level(2, "syntax", [detail])
    return level(2, "syntax", unchecked=["no node on this machine"] if detail.startswith("skipped") else [])
