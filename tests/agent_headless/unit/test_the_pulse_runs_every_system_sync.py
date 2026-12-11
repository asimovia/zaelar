"""The pulse runs every system sync from one table (operator rule 2026-12-11: the pulse is the one waker;
T-pulse-one-waker, first mover: the widgets' cycles).

An owner registers its row once (`nucleo/pulse/syncs.register`) from its own declaration — a widget's manifest
`background` — and keeps no clock: each beat starts the rows whose turn came, each as a task of its own through the
pulse's one record (`pulse/ran`), so a slow sync never holds the beat. A cycle that ran nothing (stopped, held) leaves
no record; after downtime a row starts from now, with no catch-up.
A run still going is never started twice (a duplicate send). Disarm: make `beat` start a row whose turn has not
come → the cadence case goes red; drop the in-flight check → the overlap case goes red; drop `empty` from the widget's
row → the quiet case goes red.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.pulse import syncs


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    syncs.clear()
    rows = []
    import voice.observer as obs
    monkeypatch.setattr(obs, "emit", lambda kind, label, text="", role="", extra=None:
                        rows.append({"kind": kind, "label": label, **(extra or {})}))
    yield rows
    syncs.clear()


def test_a_row_runs_on_its_cadence_and_never_holds_the_beat(clean):
    ran = []

    async def slow():
        ran.append(1)
        await asyncio.sleep(0.2)
        return "ok"

    async def go():
        syncs.register("widget:w", 10, slow)
        assert syncs.beat(100.0) == 1, "never run: it runs at once"
        assert syncs.beat(105.0) == 0 and syncs.beat(109.9) == 0, "its turn has not come"
        await asyncio.sleep(0.3)
        assert syncs.beat(110.0) == 1
        await asyncio.sleep(0.3)
    asyncio.run(go())
    assert ran == [1, 1]
    recs = [r for r in clean if r["label"] == "ran"]
    assert [(r["what"], r["whom"], r["outcome"]) for r in recs] == [("sync", "widget:w", "ok")] * 2


def test_a_run_still_going_is_never_started_twice(clean):
    """Auditor, #764: a held WhatsApp send retried by a slow run must not be sent again by the next due beat — for
    every row, at the owner: `beat` skips a row whose previous run has not ended, even when the row was registered
    again meanwhile; its next due beat after the end runs it."""
    ran = []

    async def slow():
        ran.append(1)
        await asyncio.sleep(0.2)

    async def go():
        syncs.register("connector:x:held", 8, slow)
        assert syncs.beat(0.0) == 1
        assert syncs.beat(8.0) == 0, "due, but its run is still going"
        syncs.register("connector:x:held", 8, slow)          # another send held meanwhile
        assert syncs.beat(16.0) == 0, "re-registered, still the same run going"
        await asyncio.sleep(0.3)
        assert syncs.beat(24.0) == 1, "ended: the next due beat runs it"
        await asyncio.sleep(0.3)
    asyncio.run(go())
    assert ran == [1, 1]


def test_a_widget_is_a_row_and_its_quiet_cycle_leaves_nothing(clean, monkeypatch):
    from nucleo import runstate
    from widgets import background as bg
    monkeypatch.setattr(bg.runtime, "catalog", lambda: [{"id": "w", "kind": "backed", "background": "5s"}])
    sent = []
    from widgets import supervisor
    monkeypatch.setattr(supervisor, "enqueue", lambda wid, cmd, payload: sent.append((wid, cmd)))

    async def go():
        bg.start()
        assert bg.scheduled() == ["w"] and "widget:w" in syncs.owners()
        monkeypatch.setattr(runstate, "stopped", lambda: True)
        syncs.beat(0.0)
        await asyncio.sleep(0.05)
        monkeypatch.setattr(runstate, "stopped", lambda: False)
        syncs.beat(5.0)
        await asyncio.sleep(0.05)
        await bg.stop()
    asyncio.run(go())
    assert sent == [("w", "tick")]
    assert [(r["whom"], r["outcome"]) for r in clean if r["label"] == "ran"] == [("widget:w", "owner")], \
        "the stopped cycle ran nothing and left nothing"
    assert syncs.owners() == []
