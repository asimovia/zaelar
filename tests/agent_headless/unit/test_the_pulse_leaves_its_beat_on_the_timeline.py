"""The pulse leaves its beat on the observer timeline (capture gaps, 2026-11-06).

`loop.tick` and the crons that fire (`loop.scheduled_fired`) went to the bus of in-process signals only: neither the
engine's ◷ viewer nor the operator console had an event per cycle, and the cycles were reconstructed by grouping the widgets'
own `background · tick` rows. Now `nucleo/pulse/signals._emit` mirrors the `loop.*` signals as kind `pulse`; a cycle
that took real time is `pulse · tick` with its ms. What a beat RUNS (a cron, a spark, the sleep) is recorded once by
`pulse/ran`, so those signals are not mirrored again; and a quiet cycle leaves nothing at all (operator rule
2026-12-11), not even a periodic summary.

Disarm: drop the `_mirror` call from `_emit` (or the `ms` from the loop's tick payload) → red.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.pulse import loop as nloop
from nucleo.pulse import signals


@pytest.fixture
def rows(monkeypatch):
    out: list[dict] = []
    import voice.observer as obs

    def fake_emit(kind, label, text="", role="", extra=None):
        out.append({"kind": kind, "label": label, "text": text, "role": role, **(extra or {})})
    monkeypatch.setattr(obs, "emit", fake_emit)
    monkeypatch.setattr(signals, "TICK_MIN_MS", 250)
    return out


def test_what_ran_records_itself_once_and_the_other_loop_signals_are_mirrored(rows):
    for name in ("scheduled_fired", "spark", "consolidated", "rem", "chat_digest"):
        signals._emit(f"loop.{name}", {"id": "job-7", "text": "ideas"}, mirror=False)
    assert rows == [], "what a beat runs is recorded once, by `pulse/ran`, not mirrored a second time"
    signals._emit("loop.other", {"text": "ideas " * 60, "n": 3, "promoted": None})
    signals._emit("worker.say", {"text": "not a loop signal"})
    assert [r["label"] for r in rows] == ["other"]
    assert rows[0]["n"] == 3 and "promoted" not in rows[0] and len(rows[0]["text"]) <= signals._TEXT_MAX


def test_a_quiet_tick_leaves_nothing_and_a_slow_one_stands_alone(rows):
    for n in range(1, 200):
        signals._emit("loop.tick", {"ts": 0.0, "n": n, "ms": 4})
    assert rows == [], "a quiet cycle leaves no row, and no summary of quiet cycles either (rule 2026-12-11)"
    signals._emit("loop.tick", {"ts": 0.0, "n": 200, "ms": 900})
    assert [(r["label"], r["ms"], r["n"]) for r in rows] == [("tick", 900, 200)]


def test_the_loop_measures_each_cycle_and_the_signal_carries_its_ms(monkeypatch):
    seen: list[tuple[str, dict]] = []
    lp = nloop.OrchestratorLoop()
    for name in ("_supervise_workers", "_supervise_harness", "_supervise_events",
                 "_supervise_errands", "_supervise_stale_flows", "_fire_due", "_report_wake", "_maybe_spark",
                 "_maybe_consolidate"):
        async def step(now):
            await asyncio.sleep(0)
        monkeypatch.setattr(lp, name, step)
    monkeypatch.setattr(lp, "_supervise_memory", lambda now: None)
    monkeypatch.setattr(lp, "_close_idle_session", lambda: None)
    monkeypatch.setattr(lp, "_maybe_idle_stop", lambda now: None)
    monkeypatch.setattr(nloop, "_emit", lambda topic, payload=None: seen.append((topic, payload or {})))
    asyncio.run(lp.tick())
    (topic, payload), = [s for s in seen if s[0] == "loop.tick"]
    assert payload["n"] == 1 and isinstance(payload["ms"], int) and payload["ms"] >= 0


def test_a_record_that_fails_never_stops_the_beat(monkeypatch):
    import voice.observer as obs

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(obs, "emit", boom)
    signals._emit("loop.scheduled_fired", {"id": "x", "name": "y"})      # must not raise
