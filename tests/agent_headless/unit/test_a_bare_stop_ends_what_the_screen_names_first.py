"""A bare «para» / «stop» with a ride in front and music sounding (INI-090 S6.3b, CRIT-R25e).

Declaring the ride's stop (`cycling.state.report.phase.stop = {act: pause, when: running}`) puts it in the one reading
every stop takes. The model chooses the stop from SCREEN, never from his words: this pins what it is given and what
each stop order ends.
  * SCREEN names the widget in FRONT first, right after its screen: the ride's line carries `phase=running (stop:
    pause)` before the music's `playing (stop: pause)` — what the screen state names first is the ride in front;
  * `stop_media` ends what SOUNDS (the music's declared suspension) and never pauses the ride: a ride is not media;
  * `stop_all` ends both: the music by its suspension, the ride by its declared stop through the door a tap takes.
The same with the music in front names the music first (variant: the front moves, the order follows).
Disarmed (the ride's declared stop removed from the reading) → the ride is neither named with its stop nor paused.
"""
from __future__ import annotations

import asyncio

import pytest

from tests.on_screen import show

DEV = "mobile:n1-ava"


@pytest.fixture
def ride_and_music(tmp_path, monkeypatch):
    from voice import screens
    from widgets import state, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(screens, "current", lambda: DEV)
    state._reset_for_tests()
    store.save("musica", {"yt": {"videoId": "vid00000001", "title": "Canción X", "paused": False},
                          "source": {"provider": "youtube"}})
    yield
    state._reset_for_tests()


def _report(app, **fields):
    from widgets import state
    code, got = state.report(app, {"dev": DEV, "mount": "m1", "n": 1, "full": True, "visible": True,
                                   "patch": fields, "ack": state.stamp(app)})
    assert code == 200, got


def _both_running(front: str):
    show(DEV, ["cycling", "musica"], front=front)
    _report("cycling", phase="running", recorder="here", screen="recording")
    _report("musica", playing=True, playing_id="vid00000001", muted=False, volume=80, title="Canción X")


def _line(lines, app):
    return next(i for i, x in enumerate(lines) if x.startswith(f"{app}@"))


@pytest.mark.parametrize("front,first", [("cycling", "cycling"), ("musica", "musica")])
def test_the_screen_state_names_the_front_widgets_stop_first(ride_and_music, front, first):
    from widgets import state_render
    _both_running(front)
    lines = state_render.screen().splitlines()
    assert "phase=running (stop: pause)" in lines[_line(lines, "cycling")], lines
    assert "playing (stop: pause)" in lines[_line(lines, "musica")], lines
    other = "musica" if first == "cycling" else "cycling"
    assert _line(lines, first) == 1 and _line(lines, first) < _line(lines, other), \
        f"the widget in front ({first}) is not named first: {lines}"


def _run_stop(monkeypatch, scope):
    from conversation.manager.commands import Scope
    from nucleo.acts import data_ops
    from nucleo.conversation_host import stops
    from widgets import producers
    done: list[str] = []

    async def _suspend_all(**kw):
        done.append("musica:suspend")
        return ["musica"]

    async def _dispatch(inst, act, payload):
        done.append(f"{inst}:{act}")
        return {"ok": True}
    monkeypatch.setattr(producers, "suspend_all", _suspend_all)
    monkeypatch.setattr(data_ops, "dispatch_and_report", _dispatch)
    monkeypatch.setattr(stops, "_errands", lambda: 0)
    asyncio.run(stops.HostStops().stop(Scope(scope).value, None))
    return done


def test_stop_media_ends_the_music_and_never_pauses_the_ride(ride_and_music, monkeypatch):
    _both_running("cycling")
    assert _run_stop(monkeypatch, "media") == ["musica:suspend"]


def test_stop_all_ends_the_music_and_pauses_the_ride_by_its_declared_stop(ride_and_music, monkeypatch):
    _both_running("cycling")
    done = _run_stop(monkeypatch, "all")
    assert "musica:suspend" in done and "cycling:pause" in done, done
    assert "musica:pause" not in done, "a producer is the suspension's, never stopped twice"
