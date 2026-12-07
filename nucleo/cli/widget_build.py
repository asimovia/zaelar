"""nucleo/cli/widget_build.py — the BUILDING verbs of `python -m nucleo.cli.widget`: a worker that makes or changes
a widget works on a DRAFT in its own task folder and comes back through one door.

    python -m nucleo.cli.widget draft <id>          # take a draft: widget/<id>/ in your folder (a copy if it exists)
    python -m nucleo.cli.widget requirements widget/<id> <json|@file>   # write requirements.json, its shape checked
    python -m nucleo.cli.widget check widget/<id>   # check it: the contract, its data, its syntax, how it paints, its criteria
    python -m nucleo.cli.widget install widget/<id> # install it: the door checks it again itself, keeps the previous copy

`check` prints one line per level and each problem with what failed; fix and run it again. `install` is the only way
a draft becomes a widget: nothing you write in the draft changes the catalog.
"""
from __future__ import annotations

import os

#: A check paints the widget at three sizes and runs its criteria: far longer than a data op.
_TIMEOUT_S = 300.0


def main(argv: list[str]) -> int:
    from nucleo.cli import widget as _w
    verb = argv[1]
    if len(argv) < 3:
        print(f"uso: python -m nucleo.cli.widget {verb} " + ("<widget_id>" if verb == "draft" else "<draft folder>"))
        return 2
    payload = {"verb": verb, "id": argv[2]} if verb == "draft" else {"verb": verb, "folder": os.path.abspath(argv[2])}
    if verb == "requirements":                   # its list, from an argument, a `@file` or `-` (stdin)
        got = _w._read_payload(argv[3] if len(argv) > 3 else "-", "requirements")
        payload["requirements"] = got.get("requirements") if isinstance(got, dict) else got
    res = _w._act("widget_build", payload, timeout=_TIMEOUT_S)
    out = res.get("result") if isinstance(res.get("result"), dict) else {}
    if res.get("ok") and out.get("report"):          # the report is lines for reading, not a JSON blob
        report = out.pop("report")
        print(report if isinstance(report, str) else "\n".join(report))
    return _w._report(res)
