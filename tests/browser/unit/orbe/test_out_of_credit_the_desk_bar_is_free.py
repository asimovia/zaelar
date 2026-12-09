"""Out of credit, the desktop's bottom bar is the FREE bar too (INI-089) — the phone's half and the rule:
`mobile/test_out_of_credit_is_the_free_bar.py`. The chat chevron leaves, a Top up pill to the account page arrives, and
the credit coming back undoes it, the body class being derived from the one `noCredit` state. RENDERED at 1280.
Disarm: the body class never set → the chevron stays → red.
"""
from __future__ import annotations

from tests.browser.unit.mobile.phone_page import open_phone

OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
BACK = "{cloud: true, known: true, balance: 400, capacity: 500, exhausted: null}"


def test_the_desktop_bar_is_the_free_bar():
    rail = """
      const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=2');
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
        pg.evaluate(f"() => window.__store.setEnergy({BACK})")
        pg.wait_for_timeout(50)
        assert pg.evaluate("() => document.body.classList.contains('hb-free')") is False
        assert not pg._errors, pg._errors


def test_disarm_without_the_body_class_the_chevron_stays():
    rail = """
      const { WidgetRail } = await import('/frontend/app/components/WidgetRail.js?v=2');
      document.body.append(WidgetRail());
    """
    with open_phone(rail, width=1280, height=800) as pg:
        pg.evaluate(f"() => window.__store.setEnergy({OUT})")
        pg.wait_for_timeout(50)
        pg.evaluate("() => document.body.classList.remove('hb-free')")
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#wrail .wr-fold')).display") != "none"
