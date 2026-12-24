"""The gate: `python -m widgets._host.check <folder>`. One command, ours and a creator's. It reads; it runs nothing.

Prints one line for each thing that is wrong, `file:line  W<nnn>  what is wrong → how to fix it`, and ends with 1 if there is
any. The page of rules is `widgets/CONTRACT.md`.
"""
from __future__ import annotations

import sys
from pathlib import Path

from widgets._host.check_logic import Logic
from widgets._host.check_manifest import Manifest
from widgets._host.check_view import View
from widgets._host.check_words import Words
from widgets._host.folder import Folder
from widgets._host.rules import Finding, Report


def check(root: str | Path) -> list[Finding]:
    """Everything wrong in a widget's folder, in order."""
    report = Report()
    folder = Folder(root, report)
    if folder.manifest is None:         # nothing else can be read against it
        return report.sorted()
    Manifest(folder).run()
    if any(f.code in ("W201", "W204") for f in report.found):       # a value of the wrong kind: the rest would be read against it
        return report.sorted()
    logic, view = Logic(folder), View(folder)
    logic.run()
    view.run()
    Words(folder, logic.words | view.words, logic.all_literal and view.all_literal).run()
    return report.sorted()


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not Path(argv[0]).is_dir():
        print("usage: python -m widgets._host.check <widget folder>")
        return 2
    found = check(argv[0])
    print("\n".join(map(str, found)) or "ok")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
