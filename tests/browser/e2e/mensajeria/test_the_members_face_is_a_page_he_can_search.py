"""The members face RENDERED at phone width: one page, a search that asks the server, «load more» (V2-955 M5b).

The card is the real one; its acts go to the real `data.apply_action` over a store with a group of 1,000 invented
people, and the card is painted again with `view_data()` after each act, as its host does. Rendering is the only way
to see what this is for: the box keeps his text and his focus across that repaint, typing asks once per pause and not
per key, a search is painted from the act's own answer, and nothing overflows at 375 px.
What makes a search fast is pinned as a MECHANISM, not as a time: one ask per pause of typing, an answer that is
the face alone, and ONE paint of its rows (counted). The time from the ask to the rows on screen is printed
(`MEASURED`) as information only: a wall-clock limit in a test fails by the machine's load (it read 146 ms once in a
loaded run and 26–49 ms alone), and the number that counts is M6's measurement on a quiet machine.
"""
from __future__ import annotations

import asyncio
import time

import pytest
from tests.browser import widget_client

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import data

WA, CID = "whatsapp", "1203@g.us"
FIRST = "Quinn Rowan Sasha Tavi Uma Vero Wren Xavi Yara Zoe Abel Bruna Caio Dara Enzo Fia Gael Hana Ivo Jana".split()
LAST = "Ferrer Vidal Soler Roca Pons Mora Serra Costa Font Riba".split()
_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=375">
<style>body{margin:0}#host{width:375px}</style></head><body><div id="host"></div></body></html>"""
_PAINT = """async (text) => {
  const inp = document.querySelector('.gsearch');
  let paints = 0;                                   // every time the face's rows are painted, once per paint
  const seen = new MutationObserver(() => { paints++; });
  seen.observe(document.querySelector('.gbody'), {childList: true});
  inp.focus();
  for (const ch of text) { inp.value += ch; inp.dispatchEvent(new Event('input', {bubbles: true})); await new Promise(r => setTimeout(r, 30)); }
  const want = text.toLowerCase();
  const t0 = performance.now();
  while (performance.now() - t0 < 3000) {
    const names = [...document.querySelectorAll('.gmem .gname')].map(n => n.textContent.toLowerCase());
    if (window.__asked && names.length && names.every(n => n.includes(want))) break;
    await new Promise(r => requestAnimationFrame(r));
  }
  await new Promise(r => requestAnimationFrame(r));
  await new Promise(r => setTimeout(r, 0));
  seen.disconnect();
  return {ms: performance.now() - window.__asked, rows: document.querySelectorAll('.gmem').length, paints};
}"""


@pytest.fixture
def group(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {})[WA] = {"status": "connected"}
    wstore.save("mensajeria", db)
    people = [{"id": f"{i}@lid", "phone": f"346{i:08d}", "name": f"{FIRST[i % 20]} {LAST[i % 10]} {i}",
               "admin": "owner" if i == 3 else ""} for i in range(1000)]
    msgstore.add_chats(WA, {"chats": [{"chatId": CID, "name": "Lighthouse trip", "kind": "group", "ts": time.time()}], "before": None})
    msgstore.add_chats(WA, {"chats": [{"chatId": CID, "kind": "group", "members": people}], "chatId": CID})
    data.apply_action("open", {"platform": WA, "chatId": CID})
    data.apply_action("open", {"tab": "members"})
    yield
    consent._reset_for_tests()


def test_the_face_is_one_page_searched_on_the_server_and_keeps_his_typing(group, capsys):
    acts: list = []

    def act(name, payload):
        acts.append((name, dict(payload or {})))
        return data.apply_action(name, payload or {})

    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": 375, "height": 812})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))

            async def _page(route):
                await route.fulfill(status=200, content_type="text/html", body=_HTML)
            await pg.route("http://zaelar.test/", _page)
            await pg.goto("http://zaelar.test/")
            await widget_client.mount(pg, "mensajeria")
            await pg.expose_function("__act", act)
            draw = ("d => window.render(document.getElementById('host'), d, {top: () => {}, action: async (n, p) => {"
                    " window.__asked = performance.now(); const r = await window.__act(n, p);"
                    " window.__repaint && window.__repaint(); return r; }})")
            await pg.evaluate(draw, data.view_data())
            out = {"first": await pg.evaluate(
                "() => ({rows: document.querySelectorAll('.gmem').length, head: document.querySelector('.ghead').textContent,"
                " label: document.querySelector('.gsearch').getAttribute('aria-label'),"
                " more: document.querySelector('.gmore').getAttribute('aria-label'),"
                " wide: document.documentElement.scrollWidth > 375})")}
            out["search"] = await pg.evaluate(_PAINT, "tavi roca")
            await pg.evaluate(draw, data.view_data())             # the host's repaint after the act's write
            await pg.wait_for_timeout(50)
            out["after_repaint"] = await pg.evaluate(
                "() => ({value: document.querySelector('.gsearch').value,"
                " focused: document.activeElement === document.querySelector('.gsearch'),"
                " rows: document.querySelectorAll('.gmem').length, head: document.querySelector('.ghead').textContent})")
            await pg.evaluate("() => { const i = document.querySelector('.gsearch'); i.value = ''; i.dispatchEvent(new Event('input', {bubbles: true})); }")
            await pg.wait_for_timeout(500)
            await pg.evaluate(draw, data.view_data())
            await pg.evaluate("() => document.querySelector('.gmore').click()")
            await pg.wait_for_timeout(300)
            out["window"] = await pg.evaluate("() => document.querySelectorAll('.gmem').length")
            for _ in range(4):                                    # scrolled, the rest of the page is drawn
                await pg.evaluate("() => (document.querySelector('.gsent') || document.body).scrollIntoView()")
                await pg.wait_for_timeout(120)
            out["more"] = await pg.evaluate("() => document.querySelectorAll('.gmem').length")
            out["errors"] = errors
            await b.close()
            return out
    out = asyncio.run(go())
    assert not out["errors"], out["errors"]
    first = out["first"]
    assert first["rows"] == 50 and "50" in first["head"] and "1" in first["head"], first
    assert first["label"] and first["more"] and not first["wide"], f"labels for the box and the button, no overflow: {first}"
    searches = [p for n, p in acts if n == "open" and "search" in p]
    assert searches[0] == {"tab": "members", "search": "tavi roca"}, f"nine keys, one ask: {searches}"
    assert out["search"]["rows"] == 50, out["search"]      # fifty of the thousand are a «Tavi Roca»: one page of them
    with capsys.disabled():
        print(f"\nMEASURED (information for M6, not a bound) members search-to-paint at 375 px, 1,000 members: {out['search']['ms']:.0f} ms")
    assert out["search"]["paints"] == 1, f"a search's answer is painted ONCE: {out['search']}"
    after = out["after_repaint"]
    assert after["value"] == "tavi roca" and after["focused"] and after["rows"] == 50 and "tavi roca" in after["head"], f"the repaint took his typing: {after}"
    assert out["window"] < 100, f"a long page is drawn a window at a time, not all at once: {out['window']}"
    assert out["more"] == 100, "«Cargar más» adds the next page, asked of the server, drawn as it is scrolled"
