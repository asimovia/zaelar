"""Out of credit, the desktop's bottom bar is the FREE bar too (INI-089) — the phone's half and the rule:
`mobile/test_out_of_credit_is_the_free_bar.py`. The 💬 and its process count leave, the way back to credit arrives, and the credit
coming back undoes it, the body class being derived from the one `noCredit` state. The way back sits in the LEFT half,
centred between the bar's ☰ and ⏻, as an outline (operator, 2026-12-10), and says «Mejorar» with no plan tier above 0,
«Añadir saldo» with one. RENDERED at 1280.
The bar's ☰ follows the same rule: a row shows only what its control shows, so out of credit it neither shows nor
presses captions or «only my voice».
Disarm: the menu not reading its controls → the hidden rows show; the body class never set → the 💬 stays → red; the middle's grid off → the way back is not centred.
"""
from __future__ import annotations

from tests.browser.unit.mobile.phone_page import PACK, open_phone

OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
BACK = "{cloud: true, known: true, balance: 400, capacity: 500, exhausted: null}"
TIERED = ("{cloud: true, known: true, balance: 0, capacity: 1300, plan: {key: 'p', name: 'Tiered', tier: 1}, "
        "exhausted: {reason: 'energy_denied'}}")
_PLACE = """() => { const t = document.querySelector('#wrail .wr-topup'), half = document.querySelector('#wrail .wr-mid');
  const b = (e) => e.getBoundingClientRect(), mid = (r) => (r.left + r.right) / 2, cs = getComputedStyle(t);
  return { in_half: t.parentElement === half, off: Math.abs(mid(b(t)) - mid(b(half))),
           left_of_orb: b(t).right < b(document.querySelector('#wrail .wr-centre')).left,
           fill: cs.backgroundColor, border: cs.borderTopWidth, text: t.textContent }; }"""


def test_the_desktop_bar_is_the_free_bar():
    rail = """
      const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=3');
      document.body.append(WidgetRail());
      window.__store.setAccountUrl('https://account.example.test/account');
    """
    with open_phone(rail, width=1280, height=800) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        got = pg.evaluate("""() => ({ free: document.body.classList.contains('hb-free'),
            chat: getComputedStyle(document.querySelector('#wrail .wr-chat')).display,
            topup: getComputedStyle(document.querySelector('#wrail .wr-topup')).display,
            href: document.querySelector('#wrail .wr-topup').href })""")
        assert got["free"] and got["chat"] == "none" and got["topup"] == "flex", got
        assert got["href"].endswith("#buy")
        place = pg.evaluate(_PLACE)
        assert place["in_half"] and place["off"] <= 2 and place["left_of_orb"], place
        assert place["fill"] == "rgba(0, 0, 0, 0)" and place["border"] == "1px", place
        assert place["text"] == PACK["es"]["energy.free.upgrade"], place
        pg.evaluate(f"() => window.__store.setEnergy({TIERED})")
        pg.wait_for_timeout(50)
        assert pg.evaluate(_PLACE)["text"] == PACK["es"]["energy.free.add_credit"]
        pg.evaluate("() => { const s = document.createElement('style'); s.id = 'disarm';"
                    " s.textContent = 'body.hb-free #wrail .wr-mid{display:flex!important}'; document.head.append(s); }")
        assert pg.evaluate(_PLACE)["off"] > 2, "disarm: without the half's grid the way back is not centred"
        pg.evaluate("() => document.getElementById('disarm').remove()")
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.wait_for_timeout(50)
        assert pg.evaluate("() => document.body.classList.contains('hb-free')") is False
        assert not pg._errors, pg._errors


def test_disarm_without_the_body_class_the_chat_stays():
    rail = """
      const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=3');
      document.body.append(WidgetRail());
    """
    with open_phone(rail, width=1280, height=800) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        pg.evaluate("() => document.body.classList.remove('hb-free')")
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#wrail .wr-chat')).display") != "none"


# THE ☰ OUT OF CREDIT (2026-12-10): a row shows only what its control shows — one rule read off the control
# (`BarMenu.js`), so the controls the free bar hides (captions, «only my voice») are neither shown nor pressable from
# the menu, and come back with the credit. The account row stands on a hosted engine, Settings on a self-hosted one.
_ROWS = """() => Object.fromEntries([...document.querySelectorAll('.wr-pop .wr-prow')].map(r =>
  [r.firstChild.dataset.bar, getComputedStyle(r).display !== 'none']))"""


def _desk_menu(routes=()):
    from tests.browser.unit.voice.test_four_a_side_around_the_orb import DESK
    return open_phone(DESK + "\n  window.__store.setCloudProfile({plan: 'p'});", width=1280, height=800, routes=routes)


def test_out_of_credit_the_menu_hides_what_the_bar_hides():
    with _desk_menu() as pg:
        pg.wait_for_function("() => !!document.querySelector('.wr-pop [data-ctl=\"cap\"]')", timeout=5000)
        pg.click("#wrail .wr-menu")
        rows = pg.evaluate(_ROWS)
        assert rows["cap"] and rows["lock"] and rows["account"] and not rows["settings"], rows
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(100)
        rows = pg.evaluate(_ROWS)
        assert not rows["cap"] and not rows["lock"], f"out of credit the menu must not reach what thinks aloud: {rows}"
        assert rows["cam"] and rows["face"] and rows["account"], f"the rest stays: {rows}"
        before = pg.evaluate("() => window.__store.captionsOn()")
        pg.evaluate("() => document.querySelector('.wr-pop [data-ctl=\"cap\"]').closest('.wr-prow').lastChild.click()")
        assert pg.evaluate("() => window.__store.captionsOn()") == before, "a hidden control is never pressed via its row"
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.wait_for_timeout(100)
        assert pg.evaluate(_ROWS)["cap"], "the credit back brings the row back"
        assert not pg._errors, pg._errors


def test_disarm_a_menu_that_ignores_its_controls_shows_the_hidden_rows():
    from pathlib import Path
    rel = "frontend/app/components/BarMenu.js"
    src = (Path(__file__).resolve().parents[4] / rel).read_text(encoding="utf-8")
    bad = src.replace("if (r.hidden !== off) r.hidden = off;", "")
    assert bad != src, "the mutation did not land"
    route = ((lambda url: url.split("?")[0].endswith("/" + rel)),
             (lambda r: r.fulfill(status=200, content_type="text/javascript", body=bad)))
    with _desk_menu(routes=[route]) as pg:
        pg.wait_for_function("() => !!document.querySelector('.wr-pop [data-ctl=\"cap\"]')", timeout=5000)
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.click("#wrail .wr-menu")
        pg.wait_for_timeout(100)
        assert pg.evaluate(_ROWS)["cap"], "disarmed, the hidden captions row shows — the check above sees it"
