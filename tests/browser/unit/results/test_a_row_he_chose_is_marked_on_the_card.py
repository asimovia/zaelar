"""A row he chose is marked on the card, on any sheet that holds a pick.

`choose` (a direct act, by voice) writes the sheet's `chosenId` on any sheet and reports done when it is written, but
the card only marked the pick when the producer had also sent `choosable:true`: a voice pick on any other sheet came
back «done» and the card showed no mark. The class: the card's paint gated on a flag the act does not require, so the
act's end state and the screen disagreed. The rule: the held pick is painted whenever it exists; `choosable` only
opens the click-to-choose affordance.

Acts go through the widget's own `apply_action` on an in-memory store; the card is the served `widget.js`, rendered.

Disarm: in `js/panels.js::paintResults` build `choose` from `data.choosable` alone again → red (no mark).
"""
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest

from tests.waiting import until_sync

pytest.importorskip("playwright.sync_api")

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_ROWS = [{"title": "Boat A", "url": "https://example.com/a", "price": "1 €"},
         {"title": "Boat B", "url": "https://example.com/b", "price": "2 €"}]


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def page():
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until_sync(lambda: _listening(port), "the static server to accept connections", timeout_s=10)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{port}/widgets/results/")
            pg.set_content("<div id='host'></div>")
            pg.evaluate("""async (src) => { const mod = await import(src);
                window.__render = (v) => { const h = document.getElementById('host');
                    mod.render(h, v, {action: () => Promise.resolve({ok: true}), top(){}});
                    return {chosen: [...h.querySelectorAll('.hr-card.chosen')].map(c => c.querySelector('.hr-t').textContent),
                            tags: h.querySelectorAll('.hr-chosen-tag').length,
                            clickable: h.querySelectorAll('.hr-card.choosable').length}; }; }""",
                        f"http://127.0.0.1:{port}/widgets/results/widget.js")
            yield pg
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    from widgets import store
    from widgets.results import data as d
    from widgets.results import media
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(media, "fill", lambda *a, **k: {})                     # no picture is looked for
    return d


def _shown(page, d) -> dict:
    v = d.view_data("")
    v.pop("identity", None)
    return page.evaluate("(v) => window.__render(v)", v)


def test_a_voice_pick_on_a_sheet_not_sent_as_choosable_is_marked(page, sheet):
    assert sheet.apply_action("present", {"items": _ROWS})["ok"]
    assert sheet.apply_action("choose", {"url": "https://example.com/b"})["ok"]
    out = _shown(page, sheet)
    assert out["chosen"] == ["Boat B"] and out["tags"] == 1, f"the act said done and the card shows no pick: {out}"
    assert out["clickable"] == 0, "a sheet nobody sent as choosable does not turn its cards into pickers"


def test_a_choosable_sheet_marks_its_pick_and_offers_the_click(page, sheet):
    assert sheet.apply_action("present", {"items": _ROWS, "choosable": True})["ok"]
    assert sheet.apply_action("choose", {"url": "https://example.com/a"})["ok"]
    out = _shown(page, sheet)
    assert out["chosen"] == ["Boat A"] and out["clickable"] == 2, out


def test_no_pick_no_mark(page, sheet):
    assert sheet.apply_action("present", {"items": _ROWS})["ok"]
    out = _shown(page, sheet)
    assert out == {"chosen": [], "tags": 0, "clickable": 0}, out
