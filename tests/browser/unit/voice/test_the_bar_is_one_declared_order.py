"""The bottom bar is ONE declared order, read by both shells (operator, 2026-12-10; the class: two shells declaring their
bar each on its own, so the desktop drifted from the phone). `frontend/app/lib/bar-order.js` says ☰ · 💬 · 🤖 | 🎤 | 🔊 ·
🔒 · ▦ and the menu's quick switches; the phone dock and the desktop bar seat their controls from it. RENDERED: the real
DockBar (375 px) and the real Orb docked into the real WidgetRail (1280 px):
  · each shell's sides, read off the page (`data-bar`), are the declaration filtered to the ids that shell has;
  · on the desktop the mic is at the true centre, no side carries more than MAX_A_SIDE, and everything the bar has that
    is not declared on a side is in its ☰ — the declared quick switches first;
  · back to the eye, the lid gets its nine controls back and the bar keeps only its own.
Disarm: `bar-order.js` served with 💬 and 🤖 swapped — BOTH shells must follow, which is what proves they read it.
"""
from __future__ import annotations

from pathlib import Path

from tests.browser.unit.mobile.phone_page import open_phone
from tests.browser.unit.voice.test_four_a_side_around_the_orb import DESK, PHONE

ROOT = Path(__file__).resolve().parents[4]
ORDER = "frontend/app/lib/bar-order.js"

_DECL = """async () => { const m = await import('/frontend/app/lib/bar-order.js?v=1');
  return {left: [...m.BAR.left], centre: m.BAR.centre, right: [...m.BAR.right], menu: [...m.BAR.menu], max: m.MAX_A_SIDE}; }"""
_PHONE = """() => { const s = [...document.querySelectorAll('.zm-dock .zm-side')];
  const ids = (el) => [...el.querySelectorAll(':scope > [data-bar]')].map(b => b.dataset.bar);
  return {left: ids(s[0]), right: ids(s[1]), centre: document.querySelector('.zm-dock .zm-centre [data-bar]').dataset.bar}; }"""
_DESK = """() => { const ids = (sel) => [...document.querySelectorAll(sel)].map(b => b.dataset.bar);
  const m = document.querySelector('#wrail .wr-centre [data-bar]'), r = m.getBoundingClientRect();
  return {left: ids('#wrail .wr-lhalf [data-bar]'), right: ids('#wrail .wr-rhalf [data-bar]'), centre: m.dataset.bar,
          off: Math.abs(r.left + r.width / 2 - innerWidth / 2),
          menu: [...document.querySelectorAll('.wr-pop .wr-prow > button')].map(b => b.dataset.ctl || b.dataset.bar
                || b.className.split(' ')[0])}; }"""


def _swapped():
    src = (ROOT / ORDER).read_text(encoding="utf-8")
    bad = src.replace('["menu", "chat", "bot"]', '["menu", "bot", "chat"]')
    assert bad != src, "the mutation of bar-order.js did not land"
    return (lambda url: url.split("?")[0].endswith("/" + ORDER)), \
        (lambda r: r.fulfill(status=200, content_type="text/javascript", body=bad))


def _phone(routes=()):
    with open_phone(PHONE, width=375, height=812, routes=routes) as tab:
        tab.wait_for_timeout(300)
        assert not tab._errors, tab._errors
        return tab.evaluate(_DECL), tab.evaluate(_PHONE)


def _desk(routes=(), back_to_eye=False):
    with open_phone(DESK, width=1280, height=800, routes=routes) as tab:
        tab.wait_for_function("() => !!document.querySelector('#wrail .wr-centre [data-ctl=\"mic\"]')", timeout=5000)
        decl, got = tab.evaluate(_DECL), tab.evaluate(_DESK)
        eye = None
        if back_to_eye:
            tab.evaluate("() => window.__store.setOrbDock('eye')")
            tab.wait_for_timeout(100)
            eye = tab.evaluate("""() => ({lid: [...document.querySelectorAll('#orbwrap .orbctl > button')].map(b => b.dataset.ctl),
                bar: [...document.querySelectorAll('#wrail [data-ctl]')].map(b => b.dataset.ctl)})""")
        assert not tab._errors, tab._errors
        return decl, got, eye


def test_the_phone_dock_is_the_declared_order():
    decl, got = _phone()
    assert got["left"] == decl["left"] and got["right"] == decl["right"] and got["centre"] == decl["centre"], (decl, got)


def test_the_desktop_bar_is_the_same_order_with_the_mic_at_the_centre():
    decl, got, eye = _desk(back_to_eye=True)
    want = lambda side: [i for i in decl[side] if i != "uilock"]   # noqa: E731 — the screen lock is the phone's alone
    assert got["left"] == want("left") and got["right"] == want("right"), (decl, got)
    assert got["centre"] == decl["centre"] and got["off"] <= 1, f"the mic sits at the true centre: {got}"
    assert max(len(got["left"]), len(got["right"])) <= decl["max"], got
    assert got["menu"][:2] == decl["menu"], f"the declared quick switches lead the ☰: {got['menu']}"
    assert {"cap", "pwr", "face", "hide", "show", "compact", "fit"} <= set(got["menu"]), got["menu"]
    assert eye["lid"] == ["tobar", "mic", "spk", "cam", "pwr", "cap", "chat", "bot", "lock"], eye
    assert eye["bar"] == [], f"back to the eye the bar keeps none of the lid's controls: {eye}"


def test_the_disarm_a_changed_order_moves_both_shells():
    route = _swapped()
    _, phone = _phone(routes=[route])
    _, desk, _ = _desk(routes=[route])
    assert phone["left"] == ["menu", "bot", "chat"], f"the phone did not follow the declaration: {phone}"
    assert desk["left"] == ["menu", "bot", "chat"], f"the desktop did not follow the declaration: {desk}"


def test_both_shells_seat_their_bar_from_the_one_declaration():
    for rel in ("frontend/mobile/app/shell/DockBar.js", "frontend/app/components/WidgetRail.js"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "lib/bar-order.js" in src and "barSides(" in src, f"{rel} must seat its bar from the declaration"
    assert "BAR.menu" in (ROOT / "frontend/mobile/app/shell/MenuSheet.js").read_text(encoding="utf-8")
