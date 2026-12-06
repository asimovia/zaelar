"""widgets/check/accept.py — level 4: each acceptance criterion the folder carries, checked, with its evidence.

What python can prove (a view field, an action's result, the same with the network closed) runs in a child of its
own, on a fresh container (`child.py --criteria`). What only the screen can prove (a text painted, the state the
widget said) is read off the paint level — and when this machine has no browser, that criterion is `unchecked`,
never `met`. The rows this level answers are the widget's `acceptance` collection as it would be installed.
"""
from __future__ import annotations

import time

from widgets import acceptance
from widgets.check import data, level


def _fold(v) -> str:
    from nucleo import truth
    return truth.fold(truth.scalar_text(v))


def _on_screen(check: dict, painted: dict) -> tuple[str, str]:
    """(status, evidence) of a `painted` / `state` check against what each size painted."""
    if "painted" in check:
        want = _fold(check["painted"])
        missing = [name for name, got in painted.items() if want not in _fold(got["text"])]
        return ((acceptance.UNMET, f"«{check['painted']}» is not painted at: {', '.join(missing)}") if missing
                else (acceptance.MET, f"«{check['painted']}» is painted at {', '.join(painted)}"))
    said = next((got["state"] for got in painted.values() if isinstance(got["state"], dict)), None)
    if said is None or check["state"] not in said:
        return acceptance.UNMET, f"the widget said no `{check['state']}` in its state"
    value = said[check["state"]]
    held = (_fold(value) == _fold(check["is"])) if "is" in check else bool(_fold(value))
    return (acceptance.MET if held else acceptance.UNMET), f"state {check['state']} = {value!r}"


def _painted(folder: str, wid: str, view, seen: dict) -> dict | None:
    """What each size painted for `view`: the paint level's own pass when it is the same view, else one more."""
    if seen.get("no_browser"):
        return None
    if view == seen.get("view") and seen.get("painted"):
        return seen["painted"]
    from widgets.check import paint
    try:
        _, evidence = paint.paint(folder, wid, view or {}, seen.get("shots") or paint.shots_dir(wid))
    except paint.NoBrowser as e:
        seen["no_browser"] = str(e)
        return None
    return {name: {"text": got["text"], "state": got["state"]} for name, got in evidence.items()}


def rows(folder: str, wid: str, seen: dict) -> tuple[list[dict], str]:
    """(the acceptance rows, why they could not be checked)."""
    criteria = acceptance.read(folder)
    if not criteria:
        return [], ""
    got, why = data.measure(folder, wid, criteria=True)
    if why:
        return [], why
    out, today = [], time.strftime("%Y-%m-%d")
    for n, c in enumerate(criteria):
        check, res = c.get("check") or {}, dict((got.get("criteria") or {}).get(str(n)) or {})
        if "view" in res:                                  # the screen's half: paint what python handed back
            painted = _painted(folder, wid, res["view"], seen)
            status, evidence = ((acceptance.UNCHECKED, seen["no_browser"]) if painted is None
                                else _on_screen(check, painted))
        else:
            status, evidence = res.get("status") or acceptance.UNCHECKED, res.get("evidence") or got.get("cut") or "not run"
        out.append({"id": c.get("id"), "slice": c.get("slice"), "criterion": c.get("criterion"), "check": check,
                    "status": status, "evidence": evidence,
                    "date": today, **({"returned": res["returned"]} if "returned" in res else {})})
    return out, ""


def run(folder: str, wid: str, seen: dict) -> dict:
    got, why = rows(folder, wid, seen)
    if why:
        return level(4, "accept", [why])
    seen["acceptance"] = got
    said = [{k: r[k] for k in acceptance.SPEC["fields"]} for r in got]
    return level(4, "accept",
                 [f"not met: {r['criterion']} — {r['evidence']}" for r in got if r["status"] == acceptance.UNMET],
                 unchecked=[f"{r['criterion']} — {r['evidence']}" for r in got if r["status"] == acceptance.UNCHECKED],
                 evidence={"criteria": said, "returned": {f"criterion «{r['criterion']}»": r["returned"]
                                                          for r in got if "returned" in r}})
