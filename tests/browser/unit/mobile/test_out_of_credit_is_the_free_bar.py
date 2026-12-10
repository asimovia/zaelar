"""Out of credit, the bottom bar is the FREE bar, and it goes back by itself (INI-089).

The agent keeps running with no credit (the engine's half: `test_out_of_credit_is_not_power_off.py`), so the bar must
not offer what cannot work: chat, voice, mic, speaker and the wake word leave it («only my voice», a ☰ quick switch,
leaves that page). What stays is what works by hand — the widgets, the ☰ menu, ⏻, the screen lock — and one way back
to credit, the account page's top-up. Nothing is
hidden per control by a list in the bar's code: the controls that think aloud carry one mark (`zm-thinks` on the
phone, their `data-ctl` on the desktop) and ONE state (`account-link.noCredit`) swaps the faces.

RENDERED: the real DockBar at 393×852 with touch (the desktop's WidgetRail: `orbe/test_out_of_credit_the_desk_bar_is_free.py`). Also pinned: the voice token's
`no_credit` is its own verdict (never the ⏻-off path) and the agent's state reads `free`, not `stalled`'s alarm.
Disarm: with the free state never set, the dock keeps its microphone → red.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.mobile.phone_page import open_phone, shot

SETUP = """
  window.__power = await import('/frontend/app/services/power.js?v=1');
  window.__arrival = await import('/frontend/app/services/voice-arrival.js?v=2');
  const { DockBar } = await import('/frontend/mobile/app/shell/DockBar.js?v=4');
  document.body.append(DockBar());
  window.__store.setAccountUrl('https://account.example.test/account');
"""

OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
BACK = "{cloud: true, known: true, balance: 400, capacity: 500, exhausted: null}"

_SHOWN = """() => {
  const vis = (sel) => { const e = document.querySelector(sel); return !!e && e.getClientRects().length > 0; };
  return { menu: vis('.zm-dock .zm-menu'), chat: vis('.zm-dock .zm-chat'), bot: vis('.zm-dock [data-ctl=bot]'),
           mic: vis('.zm-dock [data-ctl=mic]'), uilock: vis('.zm-dock [data-ctl=uilock]'),
           spk: vis('.zm-dock .zm-side:last-child .zm-ic:not([data-ctl])'), apps: vis('.zm-dock [data-ctl=apps]'),
           pwr: vis('.zm-dock .zm-pwr'), topup: vis('.zm-dock .zm-topup'),
           href: (document.querySelector('.zm-dock .zm-topup') || {}).href || '',
           state: window.__store.agentState(), width: document.documentElement.scrollWidth };
}"""


@pytest.fixture(scope="module")
def phone():
    with open_phone(SETUP) as pg:
        yield pg


def _dock(pg, energy: str) -> dict:
    pg.evaluate(f"() => window.__store.setEnergy({energy})")
    pg.wait_for_timeout(50)
    return pg.evaluate(_SHOWN)


def test_out_of_credit_the_dock_is_the_free_bar(phone):
    got = _dock(phone, OUT)
    shot(phone, "free-bar")
    assert not any(got[k] for k in ("chat", "bot", "mic", "spk")), f"a control that thinks stayed: {got}"
    assert all(got[k] for k in ("menu", "apps", "pwr", "topup", "uilock")), f"the free bar lost what works by hand: {got}"
    assert got["href"] == "https://account.example.test/account#buy"
    assert got["state"] == "free", "out of credit must not read as a fallen agent (stalled)"
    assert got["width"] <= 393, "the free bar keeps the dock's width"
    assert not phone._errors, phone._errors


def test_the_free_power_button_switches_the_agent_off(phone):
    _dock(phone, OUT)
    phone.evaluate("() => window.__store.setPowerOff(false)")
    phone.click(".zm-dock .zm-pwr")
    assert phone.evaluate("() => window.__store.powerOff()") is True
    assert any(p["url"] == "/api/run/stop" for p in phone._posts), "⏻ did not reach the engine's switch"
    phone.evaluate("() => window.__store.setPowerOff(false)")


def test_credit_back_brings_the_normal_dock_by_itself(phone):
    _dock(phone, OUT)
    got = _dock(phone, BACK)
    assert got["mic"] and got["chat"] and not got["topup"] and not got["pwr"], got


def test_no_credit_is_its_own_token_verdict(phone):
    v = phone.evaluate("() => [window.__arrival.tokenVerdict({error: 'no_credit'}), "
                       "window.__arrival.tokenVerdict({error: 'engine_stopped'})]")
    assert v == ["no_credit", "stopped"], "a no_credit token would take the ⏻-off path and switch the agent off"


def test_disarm_without_the_free_state_the_dock_keeps_its_microphone(phone):
    """Recompute the dock's faces as if `noCredit` never said yes: the mic must come back, so the test sees it."""
    phone.evaluate(f"() => window.__store.setEnergy({OUT})")
    phone.evaluate("() => document.querySelector('.zm-dock').classList.remove('zm-free')")
    assert phone.evaluate("() => document.querySelector('.zm-dock [data-ctl=mic]').getClientRects().length > 0") is True
    phone.evaluate(f"() => window.__store.setEnergy({BACK})")


def test_a_courtesy_lot_is_said_and_the_bar_stays_normal(phone):
    """The engine publishes a courtesy lot on the `energy` event (`limits.note_courtesy`): one info banner naming
    the agent and the amount, and the dock stays the normal one (a lot is a lease)."""
    _dock(phone, BACK)
    msg = phone.evaluate("""async () => {
        const sse = await import('/frontend/app/services/sse.js?v=6');
        window.__store.setAssistantName('Nova');
        sse.routeEvent(null, {kind: 'energy', label: 'courtesy', extra: {courtesy: 50, courtesy_left: 1}});
        const a = window.__store.alert(); window.__store.hideAlert();
        return a && {msg: a.msg, tone: a.tone};
    }""")
    assert msg == {"msg": "Nova te presta 50 de Energy para acabar lo que estaba haciendo", "tone": "info"}, msg
    assert phone.evaluate(_SHOWN)["mic"], "a courtesy lot put the free bar up"


def test_no_top_up_while_the_account_is_not_known_empty(phone):
    """V2-801: a lease nobody could renew (network) keeps the free bar but never pushes a top-up."""
    got = _dock(phone, "{cloud: true, known: true, balance: 300, capacity: 500, exhausted: {reason: 'lease_unrenewed'}}")
    assert got["pwr"] and not got["mic"] and not got["topup"], got
    _dock(phone, BACK)
