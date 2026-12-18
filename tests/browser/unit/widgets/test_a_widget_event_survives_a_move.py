"""A widget's observability event survives a refactor of the file that emits it (V2-826 §2b, refactor2710-12).

Splitting `data.py`, `owner.py` or `tasks.py` moves their `emit(...)` / `_emit(...)` calls; dropping one by accident
fails nowhere — the timeline and the Master just show less. This freezes every call under `widgets/` whose first
argument is a literal (with its second argument when that is a literal too, `None` when it is computed): a call may
move between files, never vanish. One added later passes; one retired on purpose leaves this set in the same commit.

Measured 2026-10-28 on main before the split: 85 calls. The widgets' client code (`widget.js` and `js/`) emits
nothing — the host does — so only Python is read.
"""
from __future__ import annotations

import ast
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[4]
_NAMES = ("emit", "_emit", "publish")

FROZEN = {
    ('_emit', 'click', None),
    ('_emit', 'closed_window', 'ventana cerrada (sesión guardada)'),
    ('_emit', 'cmd_error', None),
    ('_emit', 'crash', None),
    ('_emit', 'disabled', None),
    ('_emit', 'dismiss_overlay', 'cmp-accept'),
    ('_emit', 'dismiss_overlay', 'fallback'),
    ('_emit', 'dropped', None),
    ('_emit', 'import_error', None),
    ('_emit', 'launched', None),
    ('_emit', 'nav_error', None),
    ('_emit', 'navigate', None),
    ('_emit', 'no_tick', None),
    ('_emit', 'ready', 'navegador listo (Chromium se lanza al primer uso)'),
    ('_emit', 'remote_port', None),
    ('_emit', 'screenshot', None),
    ('_emit', 'start', None),
    ('_emit', 'stopped', None),
    ('_emit', 'tab_open', None),
    ('_emit', 'widget', 'action'),
    ('_emit', 'widget', 'action_refused'),
    ('_emit', 'widget', '🩹 payload con sinónimos → renombrado al manifiesto'),
    ('_emit', 'widget', None),
    ('_emit', 'youtube', None),
    ('_emit', 'yt_search', None),
    ('emit', 'backed', None),
    ('emit', 'background', None),
    ('emit', 'brain', '✅ acción irreversible confirmada (botón)'),
    ('emit', 'navegador', '🏁 hito'),
    ('emit', 'navegador', None),
    ('emit', 'panel', 'open'),
    ('emit', 'widget', "✉️ a held message's text goes to its row, not to a copy"),
    ('emit', 'widget', 'alias'),
    ('emit', 'widget', 'blank'),
    ('emit', 'widget', 'data'),
    ('emit', 'widget', 'exclusive'),
    ('emit', 'widget', 'sent'),
    ('emit', 'widget', 'show'),
    ('emit', 'widget', 'wallpaper'),
    ('emit', 'widget', '🎨 presentación: calidad de los datos'),
    ('emit', 'widget', '🚫 off-category rows filed as rejected'),
    ('emit', 'widget', '🩹 lo que el agente acababa de empezar no ocurrió — se dice'),
    ('emit', 'widget', None),
}


def _calls() -> set:
    found = set()
    for p in (ENGINE / "widgets").rglob("*.py"):
        if "/_user/" in p.as_posix() or "/_data/" in p.as_posix():
            continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call) or not n.args or not isinstance(n.args[0], ast.Constant):
                continue
            name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if name == "apply":   # the canvas door (`nucleo.acts.canvas.apply("<op>", …)`) emits ("widget", "<op>")
                found.add(("emit", "widget", n.args[0].value))
            elif name in _NAMES:
                second = n.args[1].value if len(n.args) > 1 and isinstance(n.args[1], ast.Constant) else None
                found.add((name, n.args[0].value, second))
    return found


def test_no_frozen_widget_event_vanishes():
    missing = sorted(FROZEN - _calls(), key=str)
    assert not missing, f"an event stopped being emitted under widgets/: {missing}"


#: retired on purpose by #762 (2026-12-11, the pulse is the one waker): a widget cycle's `tick` / `skip` / `error` left
#: `widgets/background.py`; each run is now ONE `pulse · ran` record, outcome included, emitted by the pulse's dispatch
#: point. A retirement leaves `FROZEN` in its own commit, and its successor is held here instead.
RETIRED = {('_emit', 'error', None), ('_emit', 'skip', None), ('_emit', 'tick', None)}


def test_a_retired_cycle_event_is_recorded_by_the_pulse_once(monkeypatch):
    """The retired `error` event is now the pulse's one record: a REAL failing cycle — a passive widget whose tick
    raises, run through its row of the pulse — leaves exactly one `pulse · ran` naming the widget and the error."""
    import asyncio

    from nucleo import runstate
    from nucleo.pulse import syncs
    from voice import observer
    from widgets import background as bg
    from widgets import hooks
    assert not RETIRED & FROZEN, "a retired event is still frozen"
    seen = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, text="", role="", extra=None:
                        seen.append((kind, label, extra or {})))
    monkeypatch.setattr(bg.runtime, "catalog", lambda: [{"id": "w", "kind": "passive", "background": "5s"}])
    monkeypatch.setattr(hooks, "has", lambda wid, name: True)
    monkeypatch.setattr(bg, "_row_due", lambda period, kind, always: lambda now, last, started: True)
    monkeypatch.setattr(runstate, "stopped", lambda: False)

    def _boom(wid):
        raise RuntimeError("the tick failed")
    monkeypatch.setattr(bg, "_call_tick", _boom)
    syncs.clear()

    async def go():
        bg.start()
        assert syncs.beat(0.0) == 1, "the widget's row ran on the pulse"
        await asyncio.sleep(0.1)
        await bg.stop()
    try:
        asyncio.run(go())
    finally:
        syncs.clear()
    recs = [(k, x.get("whom"), x.get("outcome")) for k, lbl, x in seen if lbl == "ran"]
    assert recs == [("pulse", "widget:w", "error: RuntimeError")], seen


def test_disarm_a_dropped_event_is_named():
    gone = ("emit", "widget", "data")
    assert gone in FROZEN and sorted(FROZEN - (_calls() - {gone}), key=str) == [gone]
