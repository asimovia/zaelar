"""A question the browser task puts to him is painted without naming a channel nothing guarantees.

The sheet's browser strip painted the task's question with «Responde por voz», then with «in the Chrome window», but
neither channel is a fact the card holds: no voice turn collects that answer (the field comes from the browser task,
`nucleo.sheets.browser_for` → `question`), and where the page lives differs — a window on his screen with a local
engine, a browser away from him in the cloud (`widgets/navegador/owner_login/relay_link.py`, INI-061 F3). The class:
a card names a channel no piece guarantees. So the line says only what is true in both — the task waits for his
answer — through the i18n pack, in both languages.

Disarm: put «Contéstala en la página, en la ventana de Chrome.» back as the `es` value (or «… in the Chrome window.»
as the `en` one) → red.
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
#: Words that name a channel or a place the card cannot vouch for, in either language.
_CHANNELS = ("chrome", "ventana", "window", "voz", "voice", "out loud", "página", "page")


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
    named = [w for w in _CHANNELS if w in pack[_KEY].lower()]
    assert not named, f"the {lang} line names {named}: a channel the card cannot vouch for in every deployment"
    view = {"title": "Boats", "items": [{"title": "Boat A", "url": "https://example.com/a"}],
            "browser": {"task_id": "t3", "question": "Which account?"}}
    assert page.evaluate("([v, p]) => window.__render(v, p)", [view, pack]) == pack[_KEY]
