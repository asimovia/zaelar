"""widgets/check — ONE check of a widget FOLDER, a draft included: what a worker runs on what it built, and
what the install door runs again on the exact files it installs. It lives in `widgets/` because `tests/` does
not travel in the image.

    report = check.run("/path/to/<id>")          # every level this module has
    python -m widgets.check /path/to/<id>        # the same, said in lines; exit 1 on a failure

Levels, in fixed order — a level that fails stops the ones after it, and NOTHING of the folder runs before
level 0 reads clean:

    0 static   the contract, read off the files (`validator.static_problem`), and the size of the code
    1 data     `view_data()` and every declared action, in a CHILD process over a temporary data container
    2 syntax   every client module parses as an ES module
    3 paint    the real `widget.js` mounted at three sizes (phone, its card, maximized), measured, one
               screenshot per size in `shots`
    4 accept   each acceptance criterion the folder carries (`widgets/acceptance.py`), with its evidence

Each level answers `pass`, `fail` or `unchecked`. `unchecked` is said, never counted as good: it means this
machine could not look (no node, no browser, a widget whose actions drive a connector).
"""
from __future__ import annotations

import os

PASS, FAIL, UNCHECKED, NOT_RUN = "pass", "fail", "unchecked", "not_run"


def level(n: int, name: str, problems: list | None = None, *, unchecked: list | None = None,
          evidence: dict | None = None) -> dict:
    """One level's answer: failed if it has problems, else unchecked if it could not look at everything."""
    problems, unchecked = list(problems or []), list(unchecked or [])
    status = FAIL if problems else (UNCHECKED if unchecked else PASS)
    return {"level": n, "name": name, "status": status, "problems": problems, "unchecked": unchecked,
            "evidence": evidence or {}}


def _levels() -> list:
    from widgets.check import accept, data, paint, static, syntax
    return [(0, "static", static.run), (1, "data", data.run), (2, "syntax", syntax.run), (3, "paint", paint.run),
            (4, "accept", accept.run)]


def run(folder: str, upto: int | None = None, shots: str = "") -> dict:
    """Check the widget in `folder`. Its id is the folder's name. Reads and runs copies; writes nothing there.
    `shots` is where the paint level leaves its screenshots (a temporary folder when not given)."""
    folder = os.path.abspath(folder)
    wid = os.path.basename(folder)
    out, failed, seen = [], False, {"shots": shots}   # `seen`: what one level hands a later one (the view)
    for n, name, fn in _levels():
        if upto is not None and n > upto:
            break
        if failed:
            out.append({"level": n, "name": name, "status": NOT_RUN, "problems": [], "unchecked": [], "evidence": {}})
            continue
        try:
            got = fn(folder, wid, seen)
        except Exception as e:  # noqa: BLE001 — a check that breaks is a failed check, said
            got = level(n, name, [f"the check itself broke: {type(e).__name__}: {e}"])
        out.append(got)
        failed = got["status"] == FAIL
    return {"widget": wid, "folder": folder, "ok": not failed, "levels": out,
            "unchecked": [f"{lv['name']}: {u}" for lv in out for u in lv["unchecked"]]}


#: How much of what one call returned a report line shows; the rest is counted, never dropped in silence.
RETURNED_CHARS = 400


def _cut(value) -> str:
    import json
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= RETURNED_CHARS else f"{text[:RETURNED_CHARS]}…+{len(text) - RETURNED_CHARS}"


def lines(report: dict) -> list[str]:
    """The report as a worker reads it: one line per level, each problem and each thing not checked, and what every
    call it ran RETURNED — green too: a check is how what a source answers is read."""
    out = [f"{'OK' if report['ok'] else 'FAIL'} — {report['widget']}"]
    for lv in report["levels"]:
        out.append(f"  {lv['level']} {lv['name']:7s} {lv['status']}")
        out += [f"      ✗ {p}" for p in lv["problems"]] + [f"      ? unchecked: {u}" for u in lv["unchecked"]]
        out += [f"      → {call} returned {_cut(v)}" for call, v in (lv["evidence"].get("returned") or {}).items()]
    return out
