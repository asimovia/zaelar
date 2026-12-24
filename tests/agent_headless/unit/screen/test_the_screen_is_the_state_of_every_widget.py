"""SCREEN is the state of his screens and of every widget, seen or not (plan estado-UI N1, V1, V2).

Measured: the manager's «widget in front» was not the one in front (three fronts in six runs), the panel over the
canvas reached nobody, of the other open widgets only the id travelled, and with no screen a widget read «state
unreported» — music still sounding, a countdown still running, gone from the state. The operator's rule: the state is
the WIDGET's and a screen confirms it. Now `state_render.screen()` is ONE text — SCREEN in the manager's tail, the
`screen` topic and the worker's `act state`: a line per open screen (front, full screen, out of view, panel), then a
line per widget open or with live work, its head saying how it is seen (one flag), what a screen reports said as it is
and what no screen confirms said as ORDERED, marked; FRONT is the widget really in front, its line left to SCREEN.
Disarmed (the line no screen confirms is «unreported» again; FRONT the newest opened) → red.
"""
from __future__ import annotations

import time

import pytest

from tests.on_screen import show

DEV = "desktop:n1-ava"


@pytest.fixture
def stores(tmp_path, monkeypatch):
    from widgets import state, store
    from widgets._host import bridge
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    store.save("musica", {"yt": {"videoId": "vid00000001", "title": "Canción X", "paused": False},
                          "source": {"provider": "youtube"}})
    bridge.live("timer").apply_action("set_timer", {"seconds": 600, "label": "pasta"})
    yield
    bridge.live("timer").blank()
    state._reset_for_tests()


def _report(app, **fields):
    from widgets import state
    code, got = state.report(app, {"dev": DEV, "mount": "m1", "n": 1, "full": True, "visible": True,
                                   "patch": fields, "ack": state.stamp(app)})
    assert code == 200, got


def test_with_no_screen_what_runs_is_said_as_ordered_never_unreported(stores):
    from widgets import state_render
    text = state_render.screen()
    assert text.splitlines()[0].startswith("screen (this turn): ?"), text
    assert 'musica(no-screen): playing (stop: pause), playing_id=vid00000001, title="Canción X" (ordered)' in text, text
    assert 'timer(no-screen): active (stop: pause), running=1 (ordered)' in text, text
    assert "unreported" not in text
    assert ("timer", "pause", "active=True") in state_render.stops_now("timer"), "a hidden countdown is not stopped"


def test_on_a_screen_the_canvas_the_front_and_every_widget_are_said(stores, monkeypatch):
    from nucleo.conversation_host import memory_read
    from nucleo.workers import state_now
    from voice import screens
    from widgets import state_render
    monkeypatch.setattr(screens, "current", lambda: DEV)
    show(DEV, ["mensajeria", "musica", "timer"], minimized=["timer"], panel="config")
    _report("musica", playing=True, playing_id="vid00000001", muted=False, volume=80, screen="now", title="Canción X")
    lines = state_render.screen().splitlines()
    assert lines[0] == ("screen@computer (this turn): open mensajeria, musica, timer · front mensajeria · "
                        "out of view timer · panel config over it"), lines
    assert lines[1] == "mensajeria@computer(front): ?", "unseen and unordered is unknown, never «at rest», and the " \
        "widget in front comes right after its screen"
    assert any(x.startswith("musica@computer(visible): playing (stop: pause)") and "(ordered)" not in x for x in lines)
    assert any(x.startswith("timer@computer(min): active") and x.endswith("(ordered)") for x in lines), lines
    assert memory_read.front_card() == "mensajeria", "FRONT is not the widget really in front"
    assert "app state (reported)" not in memory_read._front(), "FRONT repeats the line SCREEN carries"
    assert memory_read.topic("screen").startswith(lines[0]) and state_now.snapshot()["screen"].startswith(lines[0])


def test_the_state_fits_in_whole_lines(stores, monkeypatch):
    from widgets import state_render
    text = state_render.screen(max_chars=120)
    assert len(text) <= 120 and text.splitlines()[-1].startswith("+") and text.endswith("more"), text


def test_what_is_loaded_is_read_with_no_screen(tmp_path, monkeypatch):
    """Every widget says with no screen what is loaded on it — by the order it follows or what its `facts` derive from
    its store — never silent about it (the review's point 2: youtube, mensajeria, imagenes, documento, agenda)."""
    from widgets import state, state_render, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    store.save("mensajeria", {"active_chat": {"platform": "whatsapp", "chatId": "w1"},
                              "threads": {"whatsapp|w1": {"name": "Irene Prueba"}}, "view": {"platform": "whatsapp"}})
    store.save("youtube", {"videoId": "abcdefghijk", "title": "Una canción", "paused": False})
    store.save("imagenes", {"items": [{"title": "Un coche"}, {"title": "Otro"}], "i": 1})
    store.save("documento", {"title": "Receta", "body": "# Receta\n", "focus": {"text": "Ingredientes", "at": 1}})
    store.save("agenda", {"view": {"sel": "2026-11-27", "n": 3, "at": time.time()}})
    want = {"mensajeria": 'thread_open="Irene Prueba (whatsapp)", screen=thread, platform=whatsapp (ordered)',
            "youtube": 'title="Una canción" (ordered)', "imagenes": 'shown=2, title="Otro" (ordered)',
            "documento": 'title="Receta", at="Ingredientes" (ordered)',
            "agenda": 'view=day, date_shown="2026-11-27" (ordered)'}
    for app, tail in want.items():
        line = state_render.clause(app)
        assert line.startswith(f"{app}(no-screen): ") and line.endswith(tail), line
    state._reset_for_tests()


def test_a_closed_instance_cannot_answer_for_an_open_sibling(stores, monkeypatch):
    from widgets import state, state_render
    show(DEV, ["agenda::other"])
    _report("agenda", view="day", date_shown="2031-02-13")
    assert not state_render.read("agenda", "agenda", DEV)["surfaces"]


@pytest.mark.parametrize("day,face,date", [("2031-02-13", "day", "2031-02-13"),
                                          ("week", "week", "2031-02-10"), ("month", "month", "2031-02")])
def test_the_calendar_owes_its_rendered_view_and_date(stores, day, face, date):
    from nucleo.circuit import spec
    goal = spec.render("agenda", "show_day", {"day": day, "anchor": "2031-02-13"})
    assert goal and {c["field"]: c["is"] for c in goal["all"]} == {"report.view": face, "report.date_shown": date}


def test_the_turn_takes_no_view_from_a_sibling_or_a_different_device(stores, monkeypatch):
    from voice import screens
    from widgets import brief, state_render
    from nucleo.conversation_host import memory_read
    monkeypatch.setattr(screens, "current", lambda: DEV)
    def read(wid, instance=None, dev=None):
        rows = [("probe::2", DEV, "detail"), ("probe::1", "phone:w", "edit")]
        return {"surfaces": [{"fields": {"screen": s}} for i, d, s in rows
                             if (not instance or i == instance) and (not dev or dev == d)]}
    monkeypatch.setattr(state_render, "read", read)
    assert memory_read.reported_screen("probe::1") == brief.EVERY_SCREEN
    assert memory_read.reported_screen("probe::2") == "detail"


def test_another_surface_cannot_attest_the_requested_view(stores, monkeypatch):
    from voice import screens
    from nucleo.circuit import baseline, reported
    show(DEV, ["agenda"])
    _report("agenda", view="day", date_shown="2031-02-13")
    monkeypatch.setattr(screens, "current", lambda: "phone:w")
    clause = {"widget": "agenda", "field": "report.view"}
    assert reported.read(clause) == (reported.UNKNOWN, None)
    assert reported.read(dict(clause, dev=DEV)) == (reported.KNOWN, "day")
    assert not reported.spoke_since(clause, 0)
    assert reported.spoke_since(dict(clause, dev=DEV), 0)
    baseline.snapshot(clause)
    monkeypatch.setattr(screens, "current", lambda: DEV)
    assert reported.read(clause) == (reported.UNKNOWN, None)
