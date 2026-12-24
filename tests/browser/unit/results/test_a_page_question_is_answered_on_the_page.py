"""A question the page puts to him is answered on the page — the card never promises a voice answer.

The sheet's browser strip painted a page's question with «Responde por voz» / «Answer out loud.», but no voice turn
collects that answer: the field comes from the browser task (`nucleo.sheets.browser_for` → `question`) and nothing
reads a spoken reply against it. The class: a card names a channel no piece listens to. Collecting it would be core,
so the card says where the answer goes instead — the page, in the visible Chrome window — through the i18n pack, in
both languages.

Disarm: paint `tt("answer_voice", null, "Responde por voz.")` again in `js/panels.js::paintBrowser` → red.
"""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys

import pytest

from tests.waiting import until_sync

pytest.importorskip("playwright.sync_api")

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_KEY = "widgets.results.answer_in_page"


def _pack(lang: str) -> dict:
    return json.loads((_ENGINE / "i18n" / "genesis" / lang / "ui.json").read_text(encoding="utf-8"))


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
                window.__render = (v, pack) => { const h = document.getElementById('host');
                    mod.render(h, v, {action: () => Promise.resolve({ok: true}), top(){}, t: (k) => pack[k] || k});
                    const q = h.querySelector('.hr-navq');
                    return q ? q.querySelector('small').textContent : null; }; }""",
                        f"http://127.0.0.1:{port}/widgets/results/widget.js")
            yield pg
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_page_question_says_it_is_answered_on_the_page(page, lang):
    pack = _pack(lang)
    assert pack.get(_KEY), f"the {lang} pack carries the line the card paints under a page's question"
    assert "widgets.results.answer_voice" not in pack, "the pack still carries a voice promise nobody collects"
    view = {"title": "Boats", "items": [{"title": "Boat A", "url": "https://example.com/a"}],
            "browser": {"task_id": "t3", "question": "Which account?"}}
    assert page.evaluate("([v, p]) => window.__render(v, p)", [view, pack]) == pack[_KEY]
