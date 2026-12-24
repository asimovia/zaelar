"""The music card's Home is a face of its own, and the card reports it as `home`.

Class: an act that lands on the ADAPTIVE face is judged against a report naming the face it resolved to. Home shows
the song while one sounds and the library otherwise, and the card reported `now` or `library` — never `home`, which
its `screen` enum did not even hold. So `open_view {kind: home}` waited for `report.screen is home` forever, and
`back` (`expect: changed`) was unmet whenever Home resolved to the face it left (from the song with the song still
sounding, from the library with nothing sounding).

Driven end to end: the act through the widget's data module, the store's data painted by the REAL card in a headless
page (no sound, no network), the card's own report read through its `ctx.state`, typed by the manifest's enum and
judged by the end state the act declares, filled from its payload.
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from nucleo.circuit import spec
from tests.browser.widget_client import serve
from widgets import state_decl

_SONG = {"yt": {"videoId": "VID00000001", "title": "Bohemian Rhapsody", "artist": "Queen", "paused": False,
                "cmd_seq": 1, "volume": 70}, "source": {"provider": "youtube"}}


@pytest.fixture(scope="module")
def page():
    with serve() as port, sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page()
        pg.goto(f"http://127.0.0.1:{port}/widgets/musica/")
        pg._hb_src = f"http://127.0.0.1:{port}/widgets/musica/widget.js"
        yield pg
        browser.close()


@pytest.fixture
def card(page, monkeypatch, tmp_path):
    import widgets.store as store
    from connectors.music import registry
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(registry, "available", lambda: [])
    monkeypatch.setattr(registry, "get", lambda n: None)
    from widgets.musica import data as md

    def screen() -> str:
        """The screen the card reports after painting what the store holds now."""
        page.set_content("<div style='position:fixed;width:760px;height:580px'><div id='w' style='height:100%'>"
                         "</div></div>")
        return page.evaluate("""async ([src, data]) => { const mod = await import(src); const said = [];
            mod.render(document.getElementById('w'), data, {action: () => Promise.resolve({ok: true}),
              state: s => { if('screen' in s) said.push(s.screen); return Promise.resolve(); }, running: true});
            return said.pop(); }""", [page._hb_src, md.view_data()])
    return store, md, screen


def _met(act: str, payload: dict, seen: str, before: str) -> bool:
    field = state_decl.report_fields(state_decl.of("musica"))["screen"]
    assert state_decl.coerce(field, seen)[0], f"the card reported «{seen}», a screen its manifest does not declare"
    goal = spec._fill(spec.template_of("musica", act), payload)
    return seen == goal["is"] if "is" in goal else seen != before


@pytest.mark.parametrize("seed", [{}, _SONG], ids=["nothing_sounds", "a_song_sounds"])
def test_open_view_home_lands_on_the_face_it_asked_for(card, seed):
    store, md, screen = card
    store.save("musica", dict(seed))
    md.apply_action("open_view", {"kind": "home"})
    assert _met("open_view", {"kind": "home"}, screen(), ""), "«go home» is confirmed by the card that shows Home"


@pytest.mark.parametrize("seed,left", [({}, "library"), (_SONG, "now")], ids=["from_the_library", "from_the_song"])
def test_back_is_confirmed_even_when_home_shows_the_face_it_left(card, seed, left):
    store, md, screen = card
    store.save("musica", dict(seed))
    md.apply_action("open_view", {"kind": left})
    before = screen()
    assert before == left
    md.apply_action("back", {})
    assert _met("back", {}, screen(), before), "«back» changes the screen the card reports"
