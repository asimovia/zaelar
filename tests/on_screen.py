"""What a screen shows, put in place for a test through the screen's one door (`widgets/screen_doc.write`).

Every reader of the canvas reads the screen's document (`screen_doc.canvas`, plan estado-UI N2); a test that needs cards
«on screen» writes that document here instead of a copy the readers no longer read. Not a test file.

    show("desktop:aaa", ["agenda", "results::t1"], minimized=["agenda"])      # a desk
    show("mobile:bbb", ["musica", "agenda"], layout="deck")                     # a phone: the first is in front
    show({"desktop:aaa": ["mensajeria"], "mobile:bbb": ["mensajeria"]})         # several screens at once
"""
from __future__ import annotations

import itertools

_N = itertools.count(1)


def _rows(ids, layout, front, minimized, full) -> tuple[list[dict], str]:
    ids = [str(i) for i in ids]
    if layout == "deck":
        top = front if front is not None else (ids[0] if ids else "")
        order = ([top] if top else []) + [i for i in ids if i != top]
        return [{"id": i, "layer": k, "vis": "front" if i == top else "behind"} for k, i in enumerate(order)], top
    shown = [i for i in ids if i not in minimized]
    top = front if front is not None else (full or (shown[0] if shown else ""))
    order = ([top] if top else []) + [i for i in ids if i != top]
    rows = []
    for k, i in enumerate(order):
        vis = "min" if i in minimized else "front" if i == top else "visible"
        rows.append({"id": i, "layer": k, "vis": vis, **({"max": True} if i == full else {})})
    return rows, top


def show(dev, ids=(), *, layout: str = "windows", front: str | None = None, minimized=(), full: str = "",
         panel: str = "") -> None:
    """Screen `dev` (attached, open) shows `ids`, top layer first. A dict `{dev: ids}` sets several screens alike."""
    if isinstance(dev, dict):
        for d, i in dev.items():
            show(d, i, layout=layout, front=front, minimized=minimized, full=full, panel=panel)
        return
    from voice import screens
    from widgets import screen_doc
    if not screens.is_open(dev):            # one attach per screen, as one tab: a later `detach` closes it
        screens.attach(dev)
    rows, top = _rows(ids, layout, front, list(minimized), full)
    ok, why = screen_doc.write(dev, "test", next(_N), {"layout": layout, "front": top, "open": rows, "panel": panel})
    assert ok, f"the test's screen document was refused: {why}"


def unconfirmed(line: str) -> bool:
    """A state line no screen confirms (plan estado-UI N1): unknown (`?`) or what was ordered, marked — never
    «unreported», never «at rest» (a screen's word)."""
    body = line.split(" · facts:")[0]
    return "unreported" not in line and (body.endswith(": ?") or body.endswith("(ordered)"))
