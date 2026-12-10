"""Out of credit, the desktop's bottom bar is the FREE bar too (INI-089) — the phone's half and the rule:
`mobile/test_out_of_credit_is_the_free_bar.py`. The chat chevron leaves, the way back to credit arrives, and the credit
coming back undoes it, the body class being derived from the one `noCredit` state. The way back sits in the LEFT half,
centred between the bar's left edge and ⏻, as an outline (operator, 2026-12-10), and says «Mejorar» with no plan tier above 0,
«Añadir saldo» with one. RENDERED at 1280.
Disarm: the body class never set → the chevron stays → red; the left half's grid off → the way back is not centred.
"""
from __future__ import annotations

from tests.browser.unit.mobile.phone_page import PACK, open_phone

OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
BACK = "{cloud: true, known: true, balance: 400, capacity: 500, exhausted: null}"
TIERED = ("{cloud: true, known: true, balance: 0, capacity: 1300, plan: {key: 'p', name: 'Tiered', tier: 1}, "
        "exhausted: {reason: 'energy_denied'}}")
_PLACE = """() => { const t = document.querySelector('#wrail .wr-topup'), half = document.querySelector('#wrail .wr-lhalf');
  const b = (e) => e.getBoundingClientRect(), mid = (r) => (r.left + r.right) / 2, cs = getComputedStyle(t);
  return { in_half: t.parentElement === half, off: Math.abs(mid(b(t)) - mid(b(half))),
           left_of_orb: b(t).right < b(document.querySelector('#wrail .wr-orb')).left,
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
            fold: getComputedStyle(document.querySelector('#wrail .wr-fold')).display,
            topup: getComputedStyle(document.querySelector('#wrail .wr-topup')).display,
            href: document.querySelector('#wrail .wr-topup').href })""")
        assert got["free"] and got["fold"] == "none" and got["topup"] == "flex", got
        assert got["href"].endswith("#buy")
        place = pg.evaluate(_PLACE)
        assert place["in_half"] and place["off"] <= 2 and place["left_of_orb"], place
        assert place["fill"] == "rgba(0, 0, 0, 0)" and place["border"] == "1px", place
        assert place["text"] == PACK["es"]["energy.free.upgrade"], place
        pg.evaluate(f"() => window.__store.setEnergy({TIERED})")
        pg.wait_for_timeout(50)
        assert pg.evaluate(_PLACE)["text"] == PACK["es"]["energy.free.add_credit"]
        pg.evaluate("() => { const s = document.createElement('style'); s.id = 'disarm';"
                    " s.textContent = 'body.hb-free #wrail .wr-lhalf{display:flex!important}'; document.head.append(s); }")
        assert pg.evaluate(_PLACE)["off"] > 2, "disarm: without the half's grid the way back is not centred"
        pg.evaluate("() => document.getElementById('disarm').remove()")
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.wait_for_timeout(50)
        assert pg.evaluate("() => document.body.classList.contains('hb-free')") is False
        assert not pg._errors, pg._errors


def test_disarm_without_the_body_class_the_chevron_stays():
    rail = """
      const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=3');
      document.body.append(WidgetRail());
    """
    with open_phone(rail, width=1280, height=800) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        pg.evaluate("() => document.body.classList.remove('hb-free')")
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#wrail .wr-fold')).display") != "none"
