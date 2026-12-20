"""A held worker says its TRUE reason and is admitted by measured room, one at a time (V2-867 F0+F1).

Measured 2026-11-09: a job said «waiting for free memory» for 60 s and then «little free memory — starting anyway» on
a host with 70 % of its memory free. The hold was the voice's loop-lag shed — a fixed one-minute clock — and the
only words the wait had were the memory ones. The class, as mechanism:
  · the wait names its reason: `waiting_room` only while `admits()` is false, `waiting_voice` for a voice hold;
  · a shed names its source and ends when THAT source recovers; another source's hold stands (T591);
  · there is no deadline start, and the next worker is measured only once the previous one RUNS (T592/T593);
  · the floor is the larger of the ratio and the voice's absolute reserve (T593);
  · a body loop that stalled within `loop_hold_s` holds it as the host's (`waiting_host`, 2026-11-13 audit).

Disarms (each seen red): the reason fixed to `waiting_room`; `unshed` clearing every source; the admitted worker not
registered (no settle gate); the floor reduced to the ratio alone; the `host_stalled()` check dropped.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.workers import envelope

GB = 1024 ** 3
MB = 2 ** 20
POL = {"worker_nice": 10, "admit_free_ratio": 0.2, "pause_free_ratio": 0.1, "voice_reserve_mb": 0, "voice_lag_s": 0.5}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(envelope, "_sheds", {})
    monkeypatch.setattr(envelope, "_admitted", {})
    monkeypatch.setattr(envelope, "policy", lambda: dict(POL))


def test_a_voice_shed_on_a_roomy_host_is_said_as_the_voice_never_as_memory(monkeypatch):
    monkeypatch.setattr(envelope, "measured", lambda: (4 * GB, int(0.7 * 4 * GB)))   # 70 % free: memory is fine
    envelope.shed(60, "voice_loop", why="waiting_voice")
    said = []

    async def run():
        t = asyncio.ensure_future(envelope.wait_for_room(said.append, poll_s=0.01))
        await asyncio.sleep(0.05)
        assert not t.done(), "a shed did not hold the worker"
        envelope.unshed("voice_loop")
        return await asyncio.wait_for(t, 1.0)
    assert asyncio.run(run()) is True
    assert said == ["waiting_voice"], said
    assert "waiting_room" not in said, "the record named memory while admits() was true"


def test_the_voice_recovering_never_releases_the_watchdogs_hold(monkeypatch):
    monkeypatch.setattr(envelope, "measured", lambda: (4 * GB, int(0.7 * 4 * GB)))
    envelope.shed(60, "voice_loop", why="waiting_voice")
    envelope.shed(60, "watchdog")
    envelope.unshed("voice_loop")
    assert envelope.shedding() and envelope.reason() == "waiting_host", "the watchdog's hold went with the voice's"
    envelope.unshed("watchdog")
    assert not envelope.shedding() and envelope.reason() == ""


def test_the_loop_reading_back_under_the_bound_releases_only_the_loops_shed(monkeypatch):
    from voice import lag
    envelope.shed(60, "voice_audio", why="waiting_voice")
    lag.note(1.0, lag.LOOP)
    assert set(envelope._sheds) == {"voice_audio", "voice_loop"}
    lag.note(0.0, lag.LOOP)
    assert set(envelope._sheds) == {"voice_audio"}, "the loop's recovery released another source"


def _host(state, roomy: bool):
    """Measured memory: room for exactly one worker on a tight host (under the floor once one runs)."""
    def measured():
        if roomy:
            return 4 * GB, int(0.9 * 4 * GB)
        return (4 * GB, int(0.5 * 4 * GB)) if state["running"] == 0 else (4 * GB, int(0.05 * 4 * GB))
    return measured


async def _three(state, said):
    async def job(i):
        rec = {"runs": False}
        await envelope.wait_for_room(lambda why: said.append((i, why)), key=str(i), runs=lambda: rec["runs"],
                                     poll_s=0.01)
        state["starts"].append(i)
        await asyncio.sleep(0.03)                 # the process takes a moment to come up: memory not yet measured
        state["running"] += 1
        rec["runs"] = True
        state["peak"] = max(state["peak"], state["running"])
        await asyncio.sleep(0.08)
        state["running"] -= 1
        envelope.released(str(i))
    await asyncio.wait_for(asyncio.gather(*(job(i) for i in range(3))), 5.0)


def test_three_jobs_on_a_tight_host_run_one_then_one_then_one(monkeypatch):
    state = {"running": 0, "peak": 0, "starts": []}
    monkeypatch.setattr(envelope, "measured", _host(state, roomy=False))
    said = []
    asyncio.run(_three(state, said))
    assert state["peak"] == 1, f"{state['peak']} workers ran at once on a host with room for one"
    assert sorted(state["starts"]) == [0, 1, 2], "a job never started (or started twice)"
    reasons = {why for _, why in said}
    assert reasons <= {"queued_behind", "waiting_room"}, reasons


def test_three_jobs_on_a_roomy_host_overlap(monkeypatch):
    state = {"running": 0, "peak": 0, "starts": []}
    monkeypatch.setattr(envelope, "measured", _host(state, roomy=True))
    said = []
    asyncio.run(_three(state, said))
    assert state["peak"] >= 2, "a roomy host serialised the work"
    assert all(why == "queued_behind" for _, why in said), said   # only the settle gate, never memory or voice


def test_the_floor_is_the_larger_of_the_ratio_and_the_voice_reserve():
    pol = {**POL, "voice_reserve_mb": 768}
    assert envelope.floor(2 * GB, pol) == 768 * MB                   # a small host: the reserve governs
    assert envelope.floor(16 * GB, pol) == 0.2 * 16 * GB              # a large one: the ratio governs
    assert not envelope.admits(2 * GB, 700 * MB, pol), "the ratio alone admitted under the voice's reserve"
    assert envelope.admits(2 * GB, 800 * MB, pol)


def test_the_reserve_is_declared_data():
    import json
    import os
    path = os.path.join(os.path.dirname(envelope._HERE), "config", "resources.default.json")
    declared = json.load(open(path, encoding="utf-8"))
    assert declared["voice_reserve_mb"] > 0 and "admit_wait_s" not in declared
    assert any("voice_reserve_mb" in line for line in declared["_doc"])


def test_the_waiting_row_says_the_reason_it_was_given(monkeypatch):
    """The row's words follow the envelope's reason: the voice as the voice even with work running, memory only for
    the floor, and the running work it queues behind when another worker holds the room."""
    from types import SimpleNamespace
    from nucleo.dispatch import session as ds
    from nucleo.workers import progress, reports
    phases = []
    monkeypatch.setattr(reports, "session_phase", lambda key, p, **_kw: phases.append(p))
    monkeypatch.setattr(progress, "say", lambda key, default, **kw: key)
    for running in ([], [{"id": "9", "status": "running", "title": "the trip plan"}]):
        d = SimpleNamespace(active_sessions=lambda r=running: r, logger=SimpleNamespace(debug=print))
        for why in ("waiting_voice", "waiting_room", "queued_behind"):
            ds._say_held(d, "1", why)
    assert phases == ["waiting_voice", "waiting_room", "queued",
                      "waiting_voice", "waiting_room", "queued_behind"], phases
    whys = []                    # the record carries the reason as a CODE beside the words in his language
    monkeypatch.setattr(reports, "session_phase", lambda key, p, why="": whys.append(why))
    ds._say_held(SimpleNamespace(active_sessions=lambda: [], logger=SimpleNamespace(debug=print)), "1", "waiting_host")
    assert whys == ["waiting_host"]


def test_a_host_whose_loop_stalls_holds_the_worker_and_says_so(monkeypatch):
    """2026-11-13 audit: a laptop paging hard (swap 41.8/43 GB, the body loop stopped up to 19 s) still showed 4.7 GB
    «available» — macOS keeps inactive pages to the end — and the floor admitted. The loop is where it shows: a stall
    inside `loop_hold_s` holds a new worker with its own reason; an older one, or no window declared, holds nothing.
    Disarm (seen red): drop the `host_stalled()` check from `envelope.reason`."""
    import time
    from collections import deque
    from nucleo.pulse import loop_lag
    monkeypatch.setattr(envelope, "measured", lambda: (48 * GB, 20 * GB))      # room by any floor: memory is fine
    monkeypatch.setattr(envelope, "policy", lambda: {**POL, "loop_hold_s": 60})
    monkeypatch.setitem(loop_lag._state, "stalls", deque([(time.monotonic() - 10, time.time() - 10, 4.0, "host")]))
    assert envelope.reason() == "waiting_host"
    monkeypatch.setitem(loop_lag._state, "stalls", deque([(time.monotonic() - 300, time.time() - 300, 4.0, "host")]))
    assert envelope.reason() == "", "a stall older than the window held the worker"
    monkeypatch.setitem(loop_lag._state, "stalls", deque([(time.monotonic() - 10, time.time() - 10, 4.0, "host")]))
    monkeypatch.setattr(envelope, "policy", lambda: dict(POL))
    assert envelope.reason() == "", "no declared window holds nothing"


def test_one_short_stall_holds_nothing_and_an_answered_task_never_waits_for_the_host(monkeypatch):
    """Measured 2026-11-17: ONE 2.03 s stall — the engine's own, when a voice session starts — held the errand he had
    just ordered for 41 s, and held it again for 60 s when his yes resumed it. A paging host loses seconds of the loop,
    again and again: the hold needs `loop_hold_min_s` lost inside the window, and a task he just answered goes on."""
    import time
    from collections import deque
    from nucleo.pulse import loop_lag
    monkeypatch.setattr(envelope, "measured", lambda: (48 * GB, 20 * GB))
    monkeypatch.setattr(envelope, "policy", lambda: {**POL, "loop_hold_s": 15, "loop_hold_min_s": 3.0})
    one = (time.monotonic() - 5, time.time() - 5, 2.03, "host")
    monkeypatch.setitem(loop_lag._state, "stalls", deque([one]))
    assert envelope.reason() == "", "a single short stall held a new worker"
    two = (time.monotonic() - 2, time.time() - 2, 2.0, "host")
    monkeypatch.setitem(loop_lag._state, "stalls", deque([one, two]))
    assert envelope.reason() == "waiting_host", "a loop that keeps stalling is a host that pages"
    assert envelope.reason(answered=True) == "", "the task he just answered was held again"
    monkeypatch.setattr(envelope, "measured", lambda: (48 * GB, 1 * GB))
    assert envelope.reason(answered=True) == "waiting_room", "memory still holds anyone"


def test_the_declared_window_is_seconds_not_a_minute():
    import json
    from pathlib import Path
    pol = json.loads((Path(__file__).resolve().parents[4] / "config" / "resources.default.json").read_text("utf-8"))
    assert 0 < float(pol["loop_hold_s"]) <= 20 and float(pol["loop_hold_min_s"]) >= 2.5


def test_overlapping_holds_renew_independently_and_never_waive_the_memory_floor(monkeypatch):
    from nucleo.pulse import shed_actuators
    from voice import lag

    monkeypatch.setattr(envelope, "host_stalled", lambda: False)
    monkeypatch.setattr(envelope, "measured", lambda: (4 * GB, 2 * GB))
    lag.note(2, lag.LOOP)
    shed_actuators._engage("hold_workers")
    assert envelope.reason(answered=True) == "waiting_host"
    monkeypatch.setattr(envelope, "measured", lambda: (4 * GB, 1))
    shed_actuators._engage("hold_workers")
    assert envelope.reason(answered=True) == "waiting_room"
    shed_actuators._release("hold_workers")
    assert envelope.reason(answered=True) == "waiting_room"
    monkeypatch.setattr(envelope, "measured", lambda: (4 * GB, 2 * GB))
    assert envelope.reason() == "waiting_voice"
    lag.note(0, lag.LOOP)
    assert envelope.reason() == ""
