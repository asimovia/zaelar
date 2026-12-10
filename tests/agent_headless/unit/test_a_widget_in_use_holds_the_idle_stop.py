"""An engine never goes to sleep under a widget in use (INI-090 S6.3b).

Measured: a video playing on the phone, screen locked, Bluetooth headset — the app said the person LEFT (the page's own
media read cannot see the YouTube embed), the idle stop slept the engine a minute later, closed the voice room under
the video, and the headset's audio route changed mid-play. The idle stop knew workers and due notices, never a widget.

THE CLASS: what a widget is DOING lives in its manifest — a reported field at the `when` of its declared stop
(`state.report.<field>.stop = {act, when}`): a video playing, a ride recording, a slideshow turning. The idle stop now
reads that one declaration (`widgets/state_render.in_use`), with no widget named anywhere in the core:
  * a reported field at its stop's `when`, on an open screen, holds the stop — past the window and past «left»;
  * the same field away from it, an ORDER no screen confirms, or a screen that no longer shows the app holds nothing
    (a stale order must never keep an engine up);
  * an open widget with no stop declared (an agenda on screen) is inactive;
  * any app that declares a stop holds the same way (variant: the slideshow, the ride).
Disarmed (`idle_stop.in_use` returns "") → the hold tests go red.
"""
from __future__ import annotations

import time

import pytest

from nucleo import idle_stop, suspend
from tests.on_screen import show

DEV = "mobile:n1-ava"


@pytest.fixture
def armed(tmp_path, monkeypatch):
    """An engine whose idle stop is due now (an hour of nothing, the person left), with no endpoint: the clean exit."""
    from widgets import state, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    suspend._reset_for_tests()
    idle_stop._held["what"] = ""
    monkeypatch.setenv("ZAELAR_IDLE_STOP_MIN", "10")
    for k in ("ZAELAR_SLEEP_URL", "CONTROL_PLANE_URL", "CONTROL_PLANE_SERVICE_TOKEN", "ZAELAR_WAKE_GRACE_MIN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(idle_stop, "_readings", lambda now: (None, False, None))
    monkeypatch.setattr(idle_stop, "_last_presence", lambda: round((time.time() - 3600) * 1000))
    monkeypatch.setattr(idle_stop, "_left", lambda: round((time.time() - 1800) * 1000))
    monkeypatch.setattr(idle_stop, "_STARTED_MS", round((time.time() - 7200) * 1000))
    record: list[str] = []
    import voice.observer as observer
    monkeypatch.setattr(observer, "emit", lambda kind, label, **kw: record.append(f"{kind}:{label}:{kw.get('extra')}"))
    suspend.request_exit(lambda: record.append("exit"))
    yield record
    state._reset_for_tests()
    suspend._reset_for_tests()
    idle_stop._held["what"] = ""


def _report(app, **fields):
    from widgets import state
    code, got = state.report(app, {"dev": DEV, "mount": "m1", "n": 1, "full": True, "visible": False,
                                   "patch": fields, "ack": state.stamp(app)})
    assert code == 200, got


def _slept(record) -> bool:
    return idle_stop.maybe_stop() is True and "exit" in record


def test_a_video_playing_on_an_open_screen_holds_the_stop(armed):
    show(DEV, ["youtube"])
    _report("youtube", playing=True, playing_id="abcdefghijk", title="Una canción")
    assert idle_stop.in_use() == "youtube:playing=True"
    assert idle_stop.maybe_stop() is False and "exit" not in armed, "slept under a video playing"
    assert [r for r in armed if ":engine.held:" in r] == ["session:engine.held:{'in_use': 'youtube:playing=True'}"]
    idle_stop.maybe_stop()
    assert sum(":engine.held:" in r for r in armed) == 1, "engine.held is said once per change, never per beat"


def test_the_same_widget_at_rest_holds_nothing(armed):
    show(DEV, ["youtube"])
    _report("youtube", playing=False, playing_id="abcdefghijk")
    assert idle_stop.in_use() == ""
    assert _slept(armed)


def test_an_order_no_screen_confirms_holds_nothing(armed):
    from widgets import store
    store.save("youtube", {"videoId": "abcdefghijk", "title": "Una canción", "paused": False})
    assert idle_stop.in_use() == "", "a stale order kept the engine up"
    assert _slept(armed)


def test_a_screen_that_no_longer_shows_the_widget_holds_nothing(armed):
    show(DEV, ["youtube"])
    _report("youtube", playing=True, playing_id="abcdefghijk")
    show(DEV, ["agenda"])
    assert idle_stop.in_use() == ""
    assert _slept(armed)


def test_an_open_widget_with_nothing_running_is_inactive(armed):
    show(DEV, ["agenda"])
    _report("agenda", view="week", date_shown="2026-12-10")
    assert idle_stop.in_use() == ""
    assert _slept(armed)


@pytest.mark.parametrize("app,fields,said", [
    ("imagenes", {"slideshow": True, "shown": 3}, "imagenes:slideshow=True"),
    ("cycling", {"phase": "running", "recorder": "here"}, "cycling:phase=running"),
])
def test_any_widget_that_declares_its_stop_holds_the_same_way(armed, app, fields, said):
    show(DEV, [app])
    _report(app, **fields)
    assert idle_stop.in_use() == said
    assert idle_stop.maybe_stop() is False and "exit" not in armed


def test_unreadable_counts_as_nothing_in_use(armed, monkeypatch):
    from widgets import state_render

    def _boom():
        raise RuntimeError("reports unreadable")
    monkeypatch.setattr(state_render, "in_use", _boom)
    assert idle_stop.in_use() == ""
