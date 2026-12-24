"""A card minimised or in a hidden tab says what it knows and nothing it guessed (plan estado-UI V3–V6).

Minimising is CSS only: the card stays mounted, takes its data and reports. Four cards said wrong things meanwhile —
the sheet reported the last heading of a page nobody saw (V3), the gallery reported nothing at all (V4: only its
resize observer spoke), the timer's face fell behind counting ticks a hidden tab throttles (V5), and the map reported
a zoom fitted to a size it guessed (V6). RENDERED: the real cards through the real reporter, hidden with
`display:none` as the desk does. Disarms: each card's old line → red.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.widgets.state_card import card_page, mount, posts, push  # noqa: F401
from widgets import state, store

DEV = "desktop:hid"


@pytest.fixture
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    yield
    state._reset_for_tests()


def _hide(page):
    page.evaluate("() => { document.getElementById('w').style.display = 'none'; }")


def _patches(page) -> list[dict]:
    return [b["patch"] for b in posts(page)]


def test_a_hidden_sheet_does_not_say_a_passage(card_page, tmp_store):  # noqa: F811
    from widgets.documento import data
    data.apply_action("show", {"title": "Receta de prueba", "body": "# Receta\n\n## Ingredientes\n\nuno\n\n## Pasos\n\ndos"})
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, DEV)
    assert _patches(card_page)[-1]["at"], "a sheet on screen said no passage"
    _hide(card_page)
    data.apply_action("show", {"title": "Informe Beta", "body": "# Informe Beta\n\n## Uno\n\ntexto"})
    push(card_page, {**data.view_data(), "_rev": state.stamp("documento")})
    last = _patches(card_page)[-1]
    assert last["title"] == "Informe Beta" and "at" not in last, f"a hidden sheet said a passage: {last}"


def test_a_hidden_gallery_still_says_what_it_holds(card_page, tmp_store):  # noqa: F811
    d = {"connected": True, "items": [{"id": f"p{i}", "url": "", "date": "2024-05-01"} for i in range(3)],
         "active_filter": {"label": "playa"}, "filter_key": "||playa"}
    mount(card_page, "fotos", {**d, "_rev": 1}, DEV)
    posts(card_page)
    _hide(card_page)                                 # a hidden tab renders nothing: no resize observer ever fires
    card_page.evaluate("() => { window.ResizeObserver = class { observe() {} disconnect() {} }; }")
    push(card_page, {**d, "active_filter": {"label": "montaña"}, "filter_key": "||montaña", "_rev": 2})
    card_page.wait_for_timeout(400)
    said = _patches(card_page)
    assert said and said[-1]["filter"] == "montaña", f"a hidden gallery said nothing: {said}"


def test_a_hidden_timer_counts_by_the_clock(card_page, tmp_store):  # noqa: F811
    card_page.clock.install()
    mount(card_page, "timer", {"remaining": 10, "target_seconds": 10, "label": "pasta", "running": True,
                               "finished": False, "_rev": 1}, DEV)
    card_page.clock.fast_forward(8000)               # a throttled tab: eight seconds pass, the interval fires once
    shown = card_page.evaluate("() => document.getElementById('w').textContent")
    assert "0min 02s" in shown, f"the face counted ticks, not the clock: {shown!r}"


def test_a_hidden_map_does_not_say_a_zoom_it_guessed(card_page, tmp_store):  # noqa: F811
    d = {"places": [{"name": "Casa Lumbre", "lat": 40.41, "lon": -3.70}, {"name": "Bar Uno", "lat": 40.42, "lon": -3.71}],
         "selected": 1}
    card_page.goto(f"{card_page._hb_origin}/widgets/map/")
    mount(card_page, "map", {**d, "_rev": 1}, DEV)
    assert isinstance(_patches(card_page)[-1].get("zoom"), int), "a map on screen said no zoom"
    _hide(card_page)
    push(card_page, {**d, "selected": 2, "_rev": 2})
    last = _patches(card_page)[-1]
    assert last["selected"] == "Bar Uno" and "zoom" not in last, f"a hidden map said a zoom it guessed: {last}"

