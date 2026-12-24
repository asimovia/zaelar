"""The timer on his screen (V2-981-T3): what the old card kept, on the view that took its place.

Its two languages, his own words left as he said them, a face a phone can read and press, a hold by voice that stops the count, a
paint that writes nothing, and a new countdown that comes on screen while a hold does not bring it.
"""
from __future__ import annotations

import time

import pytest

from nucleo.acts import visibility
from tests.browser.unit.timer.test_the_timer_lives_in_the_present_engine import do, heard  # noqa: F401 — the fixture
from tests.browser.unit.widgets.test_a_contract_view_stays_in_its_frame import (  # noqa: F401 — the fixtures
    NOW, _inner, _pilot, _show, browser, outside, page)
from widgets._host import bridge

ONE = {"id": "a", "rev": 1, "label": "pasta al dente", "seconds": 300, "ends_at": NOW + 90, "left": None}
HELD = {**ONE, "ends_at": None, "left": 90}


def _seen(page, timers, lang="en", width=361):  # noqa: F811
    view, words = _pilot()
    _show(page, view, {"now": NOW, "timers": timers}, words, width=width, height=420, lang=lang)
    return _inner(page)


def _buttons(inner):
    return inner.evaluate("[...document.querySelectorAll('button')].map(b => b.textContent)")


@pytest.mark.parametrize("lang, running, held, none", [("en", ["Hold", "+1 min"], "Go on", "Timer"), ("es", ["Pausa", "+1 min"], "Seguir", "Temporizador")])
def test_it_reads_in_his_language_and_his_own_words_as_he_said_them(page, lang, running, held, none):  # noqa: F811
    inner = _seen(page, [ONE], lang)
    assert _buttons(inner)[:2] == running and "pasta al dente" in inner.inner_text("body")
    page.evaluate("said.length = 0")
    page.evaluate("(d) => view.paint(d)", {"now": NOW, "timers": [{**HELD, "label": None}]})
    page.wait_for_function("said.length > 0")
    assert _buttons(inner)[0] == held and none in inner.inner_text("body")


def test_on_a_phone_the_count_is_read_from_afar_and_every_control_is_there(page):  # noqa: F811
    inner = _seen(page, [ONE])
    size, face = inner.evaluate("""() => { const e = [...document.querySelectorAll('div')].filter(d => /^\\d+:\\d\\d$/.test(d.textContent)).pop()
        const s = getComputedStyle(e); return [parseFloat(s.fontSize), s.fontFamily] }""")
    assert size >= 40 and "mono" not in face.lower() and len(_buttons(inner)) == 3
    assert inner.evaluate("[...document.querySelectorAll('button')].every(b => b.getBoundingClientRect().height >= 44)")


def test_with_none_set_it_offers_three_starts_and_a_press_sets_one(page):  # noqa: F811
    inner = _seen(page, [])
    assert len(_buttons(inner)) == 3
    inner.locator("button").nth(1).click()
    page.wait_for_function("said.some(x => x.act)")
    assert page.evaluate("said.find(x => x.act)") == {"act": "set_timer", "fields": {"seconds": 300}}


def test_held_by_voice_the_face_stops_counting(page):  # noqa: F811
    inner = _seen(page, [ONE])
    page.evaluate("(d) => view.paint(d)", {"now": NOW, "timers": [HELD]})
    page.wait_for_function("said.length > 1")
    inner.evaluate("() => { const real = Date.now; Date.now = () => real() + 30000 }")
    page.wait_for_timeout(600)
    assert "1:30" in inner.inner_text("body")


def test_when_it_ends_he_is_told_by_its_name_in_his_language(heard):  # noqa: F811
    live = bridge.live("timer")
    for lang, said in (("es", "Se acabó el tiempo: el arroz."), ("en", None)):
        live.widget.lang = lang
        text = live.widget.sentence("done_named", {"label": "el arroz"})
        assert "el arroz" in text and (said is None or text == said)
    assert live.widget.sentence("done") != "Se acabó el tiempo."


def test_a_paint_writes_nothing_and_going_on_with_one_that_runs_keeps_its_end(heard):  # noqa: F811
    do("set_timer", seconds=300)
    live = bridge.live("timer")
    [before] = live.view_data()["timers"]
    live.widget.view(int(time.time()) + 100), live.view_data()
    assert do("resume")["error"] == "nothing_held"
    assert live.view_data()["timers"] == [before]


def test_a_new_countdown_comes_on_screen_and_a_hold_does_not_bring_it():
    got = []

    def shown(action, known=()):
        return visibility.present("timer", reason="producer-mount", action=action, src="turn:e_1", known=list(known),
                                  emit=lambda kind, label, extra: got.append((kind, label, extra["action"])))
    assert shown("set_timer") and got == [("widget", "show", "set_timer")] and shown("resume")
    assert not shown("set_timer", ["timer"]) and not shown("pause") and not shown("add_time") and not shown("remove_timer")
