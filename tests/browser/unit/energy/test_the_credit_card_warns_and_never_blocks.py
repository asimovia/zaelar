"""The credit is said by ONE corner card that never blocks (operator, 2026-11-19 → INI-089-T1, 2026-12-13).

Out of credit the agent enters the free mode and every widget still works by hand, so nothing about credit may cover
the screen. Rendered, with the REAL component (`components/EnergyNotice.js`) and its CSS:
  * under 5 % it warns, translated, saying that at zero he moves to the free version; the centre stays clickable;
  * under 1 % the page wears the critical tone (`html[data-credit]`), the voice waves turn red;
  * out of credit it says so — «from now on you are on the free version» — with Top up credit (#buy), Change
    subscription (#plans) and Free, still a corner card; Free closes it and the free bar stays;
  * paused (V2-801): no top-up; at 6 % or on self-host: nothing, and the tone is gone;
  * closed, the low card stays closed until a top-up lifts the balance above the line and it drops again.
Disarm (in this file): `account-link.js` served with its low share at 0 — the 4 % check must fail.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests.waiting import until_sync

ENGINE = Path(__file__).resolve().parents[4]
LINK = ENGINE / "frontend/app/core/account-link.js"
_ES = json.loads((ENGINE / "i18n/genesis/es/ui.json").read_text(encoding="utf-8"))
THRESHOLD = "export const LOW_SHARE = 0.05;"


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def browser_and_port():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until_sync(lambda: _listening(port), "the static server to accept connections", timeout_s=10)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            yield b, port
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


def _page(browser, port, src: str | None = None):
    pg = browser.new_page(viewport={"width": 1280, "height": 800})
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
    pg.route("**/api/i18n/bundle/*", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps({"strings": _ES})))
    if src is not None:
        pg.route("**/core/account-link.js*", lambda r: r.fulfill(status=200, content_type="text/javascript", body=src))
    pg.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
    pg.evaluate("""async () => {
        for (const h of ['/frontend/app/core/palette.css', '/frontend/app/core/shared-surfaces.css']) {
          const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = h; document.head.append(l); }
        const i18n = await import('/frontend/app/core/i18n.js?v=1');
        await i18n.loadBundle('es'); if (i18n.applyLang) await i18n.applyLang('es');
        window.__store = await import('/frontend/app/core/store.js?v=2');
        const m = await import('/frontend/app/components/EnergyNotice.js?v=2');
        document.body.append(m.EnergyNotice());
        window.__store.setAccountUrl('https://account.example.test/account');
        window.__set = (e) => window.__store.setEnergy({ cloud: true, known: true, capacity: 1000, ...e });
    }""")
    pg.wait_for_timeout(300)   # the stylesheets
    pg._errors = errors
    return pg


READ = """() => { const c = document.querySelector('.en-card'); const r = c.getBoundingClientRect();
  const mid = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
  const css = getComputedStyle(document.documentElement);
  return { shown: getComputedStyle(c).display !== 'none' && r.width * r.height > 2000, face: c.className,
           text: c.innerText, blocksCentre: !!(mid && c.contains(mid)), tone: document.documentElement.dataset.credit || '',
           wave: css.getPropertyValue('--hb-wave').trim(),
           links: [...c.querySelectorAll('a.en-btn')].filter((a) => a.getClientRects().length > 0).map((a) => a.getAttribute('href')),
           free: [...c.querySelectorAll('.en-free')].some((b) => b.getClientRects().length > 0) }; }"""


def _at(pg, e: dict) -> dict:
    pg.evaluate("(e) => window.__set(e)", e)
    pg.wait_for_timeout(30)
    return pg.evaluate(READ)


def test_under_five_percent_a_corner_card_warns_and_nothing_is_blocked(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    st = _at(pg, {"balance": 40})
    assert st["shown"] and st["tone"] == "low", f"at 4 % the warning shows and the page wears the low tone: {st}"
    assert _ES["energy.low.title"].replace("{pct}", "5") in st["text"] and "gratuita" in st["text"], st
    assert st["links"] == ["https://account.example.test/account#buy"], st
    assert not st["blocksCentre"], "a corner card, never a modal over what he is doing"
    for e, why in [({"balance": 60}, "6 % is not low"), ({"balance": 40, "cloud": False}, "self-host has no balance")]:
        st = _at(pg, e)
        assert not st["shown"] and not st["tone"] and not st["wave"], why
    assert not pg._errors, pg._errors
    pg.close()


def test_under_one_percent_the_waves_turn_red(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    low, crit = _at(pg, {"balance": 40})["wave"], _at(pg, {"balance": 5})
    assert crit["tone"] == "critical" and crit["shown"], crit
    assert low and crit["wave"] and low != crit["wave"], f"yellow under 5 %, red under 1 %: {low} / {crit['wave']}"
    assert not _at(pg, {"balance": 500})["wave"], "a top-up gives the waves their own colour back"
    pg.close()


def test_out_of_credit_is_a_card_with_the_way_back_and_free(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    st = _at(pg, {"balance": 0, "exhausted": {"reason": "balance_depleted"}})
    assert st["shown"] and "out" in st["face"] and st["tone"] == "out", st
    assert _ES["energy.out.title"] in st["text"] and "versión gratuita" in st["text"], st
    assert st["links"] == ["https://account.example.test/account#buy", "https://account.example.test/account#plans"], st
    assert st["free"] and not st["blocksCentre"], "out of credit is never a modal: the widgets work by hand"
    pg.click(".en-free")
    assert not pg.evaluate(READ)["shown"], "Free closes it (the free bar stays: noCredit)"
    st = _at(pg, {"balance": 0, "exhausted": {"reason": "lease_unrenewed"}})
    assert st["shown"] and "paused" in st["face"] and not st["links"], f"paused never pushes a top-up: {st}"
    pg.close()


def test_closed_it_stays_closed_until_a_top_up_and_a_new_drop(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    _at(pg, {"balance": 40})
    pg.click(".en-x")
    assert not pg.evaluate(READ)["shown"], "closing closes it"
    assert not _at(pg, {"balance": 30})["shown"], "it keeps spending under the line: closed stays closed"
    _at(pg, {"balance": 500})
    assert _at(pg, {"balance": 45})["shown"], "after a top-up, the next drop under the line warns again"
    pg.close()


def test_a_warning_that_never_fires_is_caught(browser_and_port):
    src = LINK.read_text(encoding="utf-8")
    assert THRESHOLD in src, "the line this disarm moves is gone — update the disarm"
    b, port = browser_and_port
    pg = _page(b, port, src=src.replace(THRESHOLD, "export const LOW_SHARE = 0;"))
    assert not _at(pg, {"balance": 40})["shown"], "the disarm stayed green"
    pg.close()
