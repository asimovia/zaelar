"""An engine never goes to sleep under a widget in use (INI-090 S6.3b).

Measured: a video playing on the phone, screen locked, Bluetooth headset — the app said the person LEFT (the page's own
media read cannot see the YouTube embed), the idle stop slept the engine a minute later, closed the voice room under
the video, and the headset's audio route changed mid-play. The idle stop knew workers and due notices, never a widget.
And again (V2-969, operator 2026-12-13): the locked phone's stream dropped, the screen counted as gone after 90 s, and
the engine slept under the video — silence read as stillness.

THE CLASS: what a widget is DOING lives in its manifest — a reported field at the `when` of its declared stop
(`state.report.<field>.stop = {act, when}`): a video playing, a ride recording, a slideshow turning. The idle stop now
reads that one declaration (`widgets/state_render.in_use`), with no widget named anywhere in the core:
  * a reported field at its stop's `when`, on an open screen, holds the stop — past the window;
  * V2-969 (operator decision, lifts CRIT-R25e for sleep): a screen gone SILENT (its stream dropped: a locked phone, a
    frozen tab) keeps its last word — in use or a doubt holds until his timeout from its last beat; still holds nothing;
  * V2-969 (awake unless provably static): a screen that shows the app and has never reported the field is a DOUBT
    and holds, on whichever open screen; so does an unreadable reading; the screen's own last word counts as said;
  * the same field reported away from it, an ORDER no screen shows, or a screen that no longer shows the app holds
    nothing (a stale order must never keep an engine up);
  * an open widget with no stop declared (an agenda on screen) is inactive;
  * any app that declares a stop holds the same way (variant: the slideshow, the ride).
Disarmed (`idle_stop.in_use` returns "") → the hold tests go red; a silent screen counted as gone
(`screen_doc.recent` reading only open screens) → the silent-hold tests go red.
"""
from __future__ import annotations

import time

import pytest

from nucleo import idle_stop, suspend
from tests.on_screen import show

DEV = "mobile:n1-ava"


@pytest.fixture
def armed(tmp_path, monkeypatch):
    """An engine whose idle stop is due now (an hour of nothing), his timeout 5 min, with no endpoint: the clean exit."""
    from config import settings
    from widgets import state, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "settings.json")
    state._reset_for_tests()
    suspend._reset_for_tests()
    idle_stop._held["what"] = ""
    monkeypatch.setenv("ZAELAR_IDLE_STOP_MIN", "10")
    for k in ("ZAELAR_SLEEP_URL", "CONTROL_PLANE_URL", "CONTROL_PLANE_SERVICE_TOKEN", "ZAELAR_WAKE_GRACE_MIN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(idle_stop, "_readings", lambda now: (None, False, None))
    monkeypatch.setattr(idle_stop, "_last_presence", lambda: round((time.time() - 3600) * 1000))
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


def test_unreadable_holds(armed, monkeypatch):
    """V2-969: when in doubt the agent stays on — an unreadable reading holds like something in use."""
    from widgets import state_render

    def _boom():
        raise RuntimeError("reports unreadable")
    monkeypatch.setattr(state_render, "in_use", _boom)
    assert idle_stop.in_use() == "unreadable"
    assert idle_stop.maybe_stop() is False and "exit" not in armed


def test_a_screen_showing_the_widget_with_no_report_yet_holds(armed):
    """V2-969 THE CLASS: a video was asked for and the card on screen has not said whether it plays — a doubt, so it
    holds."""
    from widgets import store
    store.save("youtube", {"videoId": "abcdefghijk", "title": "Una canción", "paused": False})
    show(DEV, ["youtube"])
    assert idle_stop.in_use() == "youtube:playing=?"
    assert idle_stop.maybe_stop() is False and "exit" not in armed


def test_a_report_that_has_not_said_the_stop_field_holds(armed):
    """V2-969: the card reported other fields but never whether it plays — still a doubt, so it holds."""
    from widgets import store
    store.save("youtube", {"videoId": "abcdefghijk", "title": "Una canción", "paused": False})
    show(DEV, ["youtube"])
    _report("youtube", playing_id="abcdefghijk", title="Una canción")
    assert idle_stop.in_use() == "youtube:playing=?"
    assert idle_stop.maybe_stop() is False and "exit" not in armed


def test_a_still_report_counts_even_with_an_order_it_has_not_acked(armed):
    """V2-969 variant measured on the sandbox: an empty card says `playing=false` but never acks the `close` ordered
    before it mounted. Its own word is the proof of stillness — the engine sleeps."""
    from widgets import state, store
    show(DEV, ["youtube"])
    store.save("youtube", {"videoId": "", "title": "", "paused": True})
    code, _ = state.report("youtube", {"dev": DEV, "mount": "m1", "n": 1, "full": True, "visible": True,
                                       "patch": {"playing": False}, "ack": None})
    assert code == 200
    assert idle_stop.in_use() == ""
    assert _slept(armed)


def test_a_video_playing_on_a_screen_the_card_does_not_live_on_still_holds(armed, monkeypatch):
    """V2-969: whichever screen the one-screen card is said to live on, an open screen playing it holds."""
    from voice import screens
    show(DEV, ["youtube"])
    _report("youtube", playing=True, playing_id="abcdefghijk")
    monkeypatch.setattr(screens, "playing_on", lambda app: "desktop:other")
    assert idle_stop.in_use() == "youtube:playing=True"


def test_a_card_with_nothing_loaded_is_still_though_it_never_says_so(armed):
    """V2-969 variant measured on the sandbox: an empty video card has no player, so it never reports `playing`; what
    the app orders for that field (nothing loaded) proves it still — the engine sleeps."""
    from widgets import store
    show(DEV, ["youtube"])
    store.save("youtube", {"videoId": "", "title": "", "paused": True})
    _report("youtube", screen="inicio")
    assert idle_stop.in_use() == ""
    assert _slept(armed)


def _silent_for(minutes: float) -> None:
    """The screen's stream dropped (a locked phone, a frozen tab) and it has not beaten for `minutes`."""
    from voice import screens
    with screens._mx:
        e = screens._screens[DEV]
        e["streams"], e["seen_at"] = 0, time.time() - minutes * 60
    assert not screens.is_open(DEV)


def test_a_video_on_a_screen_gone_silent_holds_until_his_timeout_from_its_last_beat(armed):
    """V2-969 THE OPERATOR'S VARIANT: the phone locked with the video playing — past GONE_AFTER_S it still holds."""
    show(DEV, ["youtube"])
    _report("youtube", playing=True, playing_id="abcdefghijk")
    _silent_for(4)
    assert idle_stop.in_use(5 * 60) == "youtube:playing=True"
    assert idle_stop.maybe_stop() is False and "exit" not in armed, "slept under a video on a locked phone"
    _silent_for(6)
    assert idle_stop.in_use(5 * 60) == "", "the ceiling is his timeout from the screen's last beat"
    assert _slept(armed)


def test_a_screen_gone_silent_with_a_doubt_holds_and_one_that_said_still_does_not(armed):
    from widgets import store
    store.save("youtube", {"videoId": "abcdefghijk", "title": "Una canción", "paused": False})
    show(DEV, ["youtube"])
    _silent_for(3)
    assert idle_stop.in_use(5 * 60) == "youtube:playing=?", "never said: silence is not stillness"
    _report("youtube", playing=False, playing_id="abcdefghijk")
    _silent_for(3)
    assert idle_stop.in_use(5 * 60) == "", "its last word was still"
    assert _slept(armed)


def test_his_timeout_set_longer_moves_the_ceiling(armed):
    from config import settings
    show(DEV, ["youtube"])
    _report("youtube", playing=True, playing_id="abcdefghijk")
    _silent_for(6)
    assert settings.update({"idle_min": 10})["ok"]
    assert idle_stop.maybe_stop() is False and "exit" not in armed, "2 → 10 min live: the silent screen holds again"


def test_a_card_opened_with_nothing_ever_asked_of_it_is_still(armed):
    """V2-969 variant measured on the sandbox: the video card opened by hand in a fresh workspace — no store, no report
    of `playing` — held the engine up for 12 min. Nothing was ever asked of it: provably still."""
    show(DEV, ["youtube"])
    assert idle_stop.in_use() == ""
    assert _slept(armed)


def test_a_screen_whose_document_is_unknown_holds_as_a_doubt(armed):
    """V2-969 (Advisor patch-read): a host restoring reports `unknown` — what it shows is a doubt, never still; open or
    silent within his timeout it holds, past it nothing."""
    from widgets import screen_doc
    show(DEV, ["agenda"])
    ok, why = screen_doc.write(DEV, "test", 10_000, {"layout": "deck", "unknown": True})
    assert ok, why
    assert idle_stop.in_use() == "screen:restoring=?"
    assert idle_stop.maybe_stop() is False and "exit" not in armed
    _silent_for(3)
    assert idle_stop.in_use(5 * 60) == "screen:restoring=?"
    _silent_for(6)
    assert idle_stop.in_use(5 * 60) == ""
