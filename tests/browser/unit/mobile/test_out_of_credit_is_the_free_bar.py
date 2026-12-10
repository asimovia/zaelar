"""Out of credit, the bottom bar is the FREE bar, and it goes back by itself (INI-089).

The agent keeps running with no credit (the engine's half: `test_out_of_credit_is_not_power_off.py`), so the bar must
not offer what cannot work: chat, voice, mic, speaker and the wake word leave it («only my voice», a ☰ quick switch,
leaves that page). What stays is what works by hand — the widgets, the ☰ menu, ⏻, the screen lock — and one way back
to credit, the account page's top-up. Nothing is
hidden per control by a list in the bar's code: the controls that think aloud carry one mark (`zm-thinks` on the
phone, their `data-ctl` on the desktop) and ONE state (`account-link.noCredit`) swaps the faces.

THE FREE DOCK'S LAYOUT (operator, 2026-12-10): ☰ and ▦ at the edges, ⏻ on the screen's centre, and the way back to
credit in the LEFT half, centred between ☰ and ⏻, mirroring the padlock on the right; an OUTLINE (1 px, no fill) that
lights on touch. Its words say what it does, by the plan the gauge already reads: «Mejorar»/«Upgrade» with no plan tier above 0,
«Añadir saldo»/«Add credit» with one (`creditAction`). Rendered at 393 and at 375, where «Añadir saldo» must fit whole.
Disarm: the link put back in the right half → the balance check is red.

RENDERED: the real DockBar at 393×852 with touch (the desktop's WidgetRail: `orbe/test_out_of_credit_the_desk_bar_is_free.py`). Also pinned: the voice token's
`no_credit` is its own verdict (never the ⏻-off path) and the agent's state reads `free`, not `stalled`'s alarm.
Disarm: with the free state never set, the dock keeps its microphone → red.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.mobile.phone_page import PACK, open_phone, shot

SETUP = """
  window.__power = await import('/frontend/app/services/power.js?v=1');
  window.__arrival = await import('/frontend/app/services/voice-arrival.js?v=2');
  const { DockBar } = await import('/frontend/mobile/app/shell/DockBar.js?v=5');
  document.body.append(DockBar());
  window.__store.setAccountUrl('https://account.example.test/account');
"""

OUT = "{cloud: true, known: true, balance: 0, capacity: 500, exhausted: {reason: 'energy_denied'}}"
OUT_FREE_PLAN = ("{cloud: true, known: true, balance: 0, capacity: 500, plan: {key: 'free', name: 'Free', tier: 0}, "
                 "exhausted: {reason: 'energy_denied'}}")
OUT_TIERED = ("{cloud: true, known: true, balance: 0, capacity: 1300, plan: {key: 'p', name: 'Tiered', tier: 1}, "
                 "exhausted: {reason: 'energy_denied'}}")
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


# ── the layout and the words (operator, 2026-12-10) ──────────────────────────────────────────────────────────────
_GEOMETRY = """() => {
  const q = (sel) => document.querySelector('.zm-dock ' + sel), box = (e) => e.getBoundingClientRect();
  const menu = box(q('.zm-menu')), pwr = box(q('.zm-pwr')), centre = box(q('.zm-centre')), top = q('.zm-topup');
  const t = box(top), lock = box(q('[data-ctl=uilock]')), apps = box(q('[data-ctl=apps]')), cs = getComputedStyle(top);
  const mid = (a, b) => (a + b) / 2, W = document.documentElement.clientWidth;
  return { W, in_left_half: top.parentElement === document.querySelector('.zm-dock .zm-side'),
           pwr_off_centre: Math.abs(mid(pwr.left, pwr.right) - W / 2),
           topup_off_centre: Math.abs(mid(t.left, t.right) - mid(menu.right, centre.left)),
           lock_off_centre: Math.abs(mid(lock.left, lock.right) - mid(centre.right, apps.left)),
           menu_at_edge: menu.left <= 4, apps_at_edge: apps.right >= W - 4,
           clear_of_pwr: t.right <= pwr.left, fits: top.scrollWidth <= top.clientWidth,
           fill: cs.backgroundColor, border: cs.borderTopWidth, text: top.textContent, width: document.documentElement.scrollWidth };
}"""


def _balanced(g: dict) -> bool:
    return (g["in_left_half"] and g["pwr_off_centre"] <= 1 and g["topup_off_centre"] <= 2 and g["lock_off_centre"] <= 2
            and g["menu_at_edge"] and g["apps_at_edge"] and g["clear_of_pwr"] and g["fits"] and g["width"] <= g["W"])


def test_the_way_back_to_credit_says_what_it_does(phone):
    """No plan, or `plan.tier` 0 → «Mejorar»; a tier above 0 → «Añadir saldo». Same destination."""
    es = PACK["es"]
    for energy, key in ((OUT, "energy.free.upgrade"), (OUT_FREE_PLAN, "energy.free.upgrade"),
                        (OUT_TIERED, "energy.free.add_credit")):
        got = _dock(phone, energy)
        assert got["topup"] and got["href"].endswith("/account#buy"), got
        assert phone.evaluate(_GEOMETRY)["text"] == es[key], (energy, key)
    assert phone.evaluate(
        "async () => { const m = await import('/frontend/app/core/account-link.js?v=3'); "
        "return [m.creditAction(null), m.creditAction({plan: {tier: 0}}), m.creditAction({plan: {tier: 3}})]; }"
    ) == ["upgrade", "upgrade", "add_credit"]
    _dock(phone, BACK)


@pytest.mark.parametrize("width", [393, 375])
def test_the_free_dock_is_balanced_around_the_power_button(phone, width):
    phone.set_viewport_size({"width": width, "height": 852})
    try:
        for energy in (OUT_FREE_PLAN, OUT_TIERED):   # the short label and the long one
            g = _dock(phone, energy) and phone.evaluate(_GEOMETRY)
            shot(phone, f"free-bar-{width}-{'tiered' if 'tier: 1' in energy else 'free'}")
            assert _balanced(g), g
            assert g["fill"] in ("rgba(0, 0, 0, 0)", "transparent"), f"the way back is an outline, not a fill: {g}"
            assert g["border"] == "1px", g
        assert not phone._errors, phone._errors
    finally:
        phone.set_viewport_size({"width": 393, "height": 852})
        _dock(phone, BACK)


def test_disarm_the_way_back_in_the_right_half_is_not_balanced(phone):
    """Put the link back where it was (the right half, before ▦): the balance check must see it."""
    _dock(phone, OUT_TIERED)
    assert _balanced(phone.evaluate(_GEOMETRY))
    phone.evaluate("""() => { const a = document.querySelector('.zm-dock .zm-topup'), home = a.parentElement;
        const apps = document.querySelector('.zm-dock [data-ctl=apps]'); apps.parentElement.insertBefore(a, apps);
        window.__home = home; }""")
    assert not _balanced(phone.evaluate(_GEOMETRY))
    phone.evaluate("""() => { const a = document.querySelector('.zm-dock .zm-topup');
        window.__home.append(a); }""")
    _dock(phone, BACK)
