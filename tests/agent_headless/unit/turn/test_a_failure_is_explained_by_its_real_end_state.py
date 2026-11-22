"""A failure is explained by the errand's real end state, never by an invented one (node 2.458).

three-tasks-at-once (EN, 2026-10-11 02:58), t7: «the widget got built and then everything got wiped in a reset» —
`resets_during_round: 0`. The game had been DROPPED by a «no» the gate read off a sentence about monitors, and from
then on the state said nothing about it; asked, the model made a cause up. Later, the rebuilt game's worker died on
«the agent timed out» (every platform-game build of the last days hit the generator's cap) and the operator was told
only «I couldn't build the widget».

  · the generator's timeout reaches him as its reason (his «no» is the row's own end, cancelled with its outcome).
"""
from __future__ import annotations

import asyncio

GAME = "Build a playable platform game widget, Super Mario style, with coins"


def test_the_generator_timeout_is_said(monkeypatch):
    from widgets import generator
    from nucleo.agentes import code as _code
    from nucleo.workers.providers import generator as gs
    monkeypatch.setattr(generator, "generate_widget", lambda *a, **k: {"ok": False, "error": "the agent timed out"})
    monkeypatch.setattr(_code, "widget_action", lambda req: ("create", ""))
    b = gs.GeneratorBackend()
    b._task_id = "8"
    asyncio.run(b._drive(GAME))
    results = []
    while not b._q.empty():
        ev = b._q.get_nowait()
        if ev.type == "result":
            results.append(ev.data.get("summary"))
    assert results and "se le acabó el tiempo" in results[0], results
