"""V2-961 P3a — the replay is the recorder's guard: the made-up ride of `replay/ride.json`, played through the
actions the phone uses (`start`, `claim`, a `samples` batch every 5 s, `pause`, `resume`, `stop`), saves exactly the
figures of `replay/golden.json`, which was written from this input on main before the live pages moved.

A screen change never moves them; a recorder change that does says so in its own PR and rewrites the golden there.
The browser half (the same file through `ctx.device().activity()` and `ride.js`'s queue) is in
test_the_live_ride_is_one_screen_with_three_pages.py.
"""
from __future__ import annotations

import copy
import json

import pytest

from tests.browser.unit.cycling import replay


@pytest.fixture
def clock(monkeypatch, cyc):
    import time as _time
    now = [replay.T0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def _ms(iso: str) -> int:
    from datetime import datetime
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def _golden() -> dict:
    with open(replay.GOLDEN, encoding="utf-8") as f:
        return json.load(f)


def test_the_replayed_ride_saves_the_golden_figures(cyc, clock):
    got = replay.play(cyc, clock)
    assert got == _golden()
    assert got["events"] and "gap_straight" in got["events"] and got["passes"], got   # the file reaches each case
    acts = [st["action"] for st in replay.load()["steps"]]
    assert "pause" in acts and "resume" in acts, acts                                 # ...the pause by name
    r = got["ride"]
    wall = (_ms(r["ended_at"]) - _ms(r["started_at"])) // 1000
    assert r["duration_sec"] < wall, (r["duration_sec"], wall)                       # ...and it is not counted


def test_disarm_a_changed_ride_is_seen(cyc, clock):
    ride = copy.deepcopy(replay.load())
    for st in ride["steps"]:
        if st["action"] == "samples":
            for s in st["samples"]:
                if s["kind"] == "heart_rate":
                    s["bpm"] += 1                        # one beat more all along: the saved heart rate moves
    assert replay.play(cyc, clock, ride) != _golden()
