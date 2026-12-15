"""Out of credit, the desktop's bottom bar is the FREE bar too (INI-089) — the phone's half and the rule:
`mobile/test_out_of_credit_is_the_free_bar.py`. It is the SAME dock (`components/Dock.js`): its `zm-free` face, derived
from the one `noCredit` state, takes the 💬 and what thinks aloud away and brings the way back to credit, and the credit
coming back undoes it. The way back sits in the LEFT half, centred between the bar's ☰ and the centre, as an outline
(operator, 2026-12-10), and says «Mejorar» with no plan tier above 0, «Añadir saldo» with one. RENDERED at 1280.
The bar's ☰ is the one ☰ both shells read (`lib/menu-def.js`): out of credit it carries nothing that thinks aloud
(captions, the voice), and the rows come back with the credit.
Disarm: the dock without its free face → the 💬 stays; the menu ignoring `THINKS` → the captions row shows; the left
half's grid off → the way back is not centred.
"""
from __future__ import annotations

from pathlib import Path

from tests.browser.unit.mobile.phone_page import PACK, open_phone

ROOT = Path(__file__).resolve().parents[4]
OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
BACK = "{cloud: true, known: true, balance: 400, capacity: 500, exhausted: null}"
TIERED = ("{cloud: true, known: true, balance: 0, capacity: 1300, plan: {key: 'p', name: 'Tiered', tier: 1}, "
        "exhausted: {reason: 'energy_denied'}}")
RAIL = """
  const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=3');
  document.body.append(WidgetRail());
  window.__store.setAccountUrl('https://account.example.test/account');
"""
_PLACE = """() => { const t = document.querySelector('#wrail .zm-topup'), b = (e) => e.getBoundingClientRect();
  const menu = b(document.querySelector('#wrail [data-bar=menu]')), centre = b(document.querySelector('#wrail .zm-centre'));
  const mid = (b(t).left + b(t).right) / 2, cs = getComputedStyle(t);
  return { in_left: !!t.closest('.zm-left'), off: Math.abs(mid - (menu.right + centre.left) / 2),
           left_of_centre: b(t).right < centre.left, fill: cs.backgroundColor, border: cs.borderTopWidth, text: t.textContent }; }"""


def _mutated(rel, old, new):
    src = (ROOT / rel).read_text(encoding="utf-8")
    bad = src.replace(old, new)
    assert bad != src, f"the mutation of {rel} did not land"
    return ((lambda url: url.split("?")[0].endswith("/" + rel)),
            (lambda r: r.fulfill(status=200, content_type="text/javascript", body=bad)))


def test_the_desktop_bar_is_the_free_bar():
    with open_phone(RAIL, width=1280, height=800) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        got = pg.evaluate("""() => ({ free: document.querySelector('#wrail .zm-dock').classList.contains('zm-free'),
            chat: getComputedStyle(document.querySelector('#wrail .wr-chat')).display,
            topup: getComputedStyle(document.querySelector('#wrail .zm-topup')).display,
            href: document.querySelector('#wrail .zm-topup').href })""")
        assert got["free"] and got["chat"] == "none" and got["topup"] == "flex", got
        assert got["href"].endswith("#buy")
        place = pg.evaluate(_PLACE)
        assert place["in_left"] and place["off"] <= 24 and place["left_of_centre"], place
        assert place["fill"] == "rgba(0, 0, 0, 0)" and place["border"] == "1px", place
        assert place["text"] == PACK["es"]["energy.free.upgrade"], place
        pg.evaluate(f"() => window.__store.setEnergy({TIERED})")
        pg.wait_for_timeout(50)
        assert pg.evaluate(_PLACE)["text"] == PACK["es"]["energy.free.add_credit"]
        pg.evaluate("() => { const s = document.createElement('style'); s.id = 'disarm';"
                    " s.textContent = '#wrail .zm-dock.zm-free .zm-left{display:flex!important}'; document.head.append(s); }")
        assert pg.evaluate(_PLACE)["off"] > 24, "disarm: without the half's grid the way back is not centred"
        pg.evaluate("() => document.getElementById('disarm').remove()")
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.wait_for_timeout(50)
        assert pg.evaluate("() => document.querySelector('#wrail .zm-dock').classList.contains('zm-free')") is False
        assert not pg._errors, pg._errors


def test_disarm_without_the_free_face_the_chat_stays():
    route = _mutated("frontend/app/components/Dock.js", '(noCredit(store.energy()) ? " zm-free" : "")', '""')
    with open_phone(RAIL, width=1280, height=800, routes=[route]) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#wrail .wr-chat')).display") != "none"


# THE ☰ OUT OF CREDIT: the one ☰'s rule (`lib/menu-def.js` THINKS) — what thinks aloud leaves with the credit.
_ROWS = "() => [...document.querySelectorAll('.wr-pop .wr-prow')].map(r => r.dataset.id)"


def _desk_menu(routes=()):
    return open_phone(RAIL + "\n  window.__store.setCloudProfile({plan: 'p'});", width=1280, height=800, routes=routes)


def test_out_of_credit_the_menu_carries_nothing_that_thinks_aloud():
    with _desk_menu() as pg:
        pg.click("#wrail [data-bar=menu]")
        rows = pg.evaluate(_ROWS)
        assert {"cap", "voice", "account", "settings", "face"} <= set(rows), rows
        pg.click("#wrail [data-bar=menu]")
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.click("#wrail [data-bar=menu]")
        rows = pg.evaluate(_ROWS)
        assert "cap" not in rows and "voice" not in rows, f"out of credit the menu must not reach what thinks aloud: {rows}"
        assert {"face", "account", "energy"} <= set(rows), f"the rest stays: {rows}"
        pg.click("#wrail [data-bar=menu]")
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.click("#wrail [data-bar=menu]")
        assert "cap" in pg.evaluate(_ROWS), "the credit back brings the row back"
        assert not pg._errors, pg._errors


def test_disarm_a_menu_that_ignores_thinks_shows_the_captions():
    route = _mutated("frontend/app/lib/menu-def.js", "&& !(free && THINKS.includes(id))", "")
    with _desk_menu(routes=[route]) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.click("#wrail [data-bar=menu]")
        assert "cap" in pg.evaluate(_ROWS), "disarmed, the captions row shows — the check above sees it"
