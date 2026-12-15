"""The bottom bar is ONE declared order and ONE dock, mounted by both shells (operator, 2026-12-10 and 2026-12-15; the
class: one control surface with two implementations that drifted). `frontend/app/lib/bar-order.js` says
☰ · 💬 · 🤖 · «only my voice» | 🎤 | 🔊 · 📷 · 🔒 · ▦ and which switches only a WIDE dock carries; `components/Dock.js` seats
them, and the phone (DockBar.js) and the desktop (WidgetRail.js) lend it only what is theirs. RENDERED: the real
DockBar (375 px) and the real WidgetRail (1280 px):
  · each shell's sides, read off the page (`data-bar`), are the declaration filtered to the ids that shell has;
  · a narrow dock hides the wide-only switches (they are the ☰'s quick switches there), a wide one shows them;
  · on the desktop the mic is at the true centre and the ☰ is the one ☰ (`lib/menu-def.js`) minus what the dock shows;
  · back to the eye, the lid keeps its nine controls: the dock no longer borrows them.
Disarm: `bar-order.js` served with 💬 and 🤖 swapped — BOTH shells must follow, which is what proves they read it.
"""
from __future__ import annotations

from pathlib import Path

from tests.browser.unit.mobile.phone_page import open_phone
from tests.browser.unit.voice.test_four_a_side_around_the_orb import DESK, PHONE

ROOT = Path(__file__).resolve().parents[4]
ORDER = "frontend/app/lib/bar-order.js"

_DECL = """async () => { const m = await import('/frontend/app/lib/bar-order.js?v=2');
  return {left: [...m.BAR.left], centre: m.BAR.centre, right: [...m.BAR.right], wide: [...m.BAR.wide], max: m.MAX_A_SIDE}; }"""
_SIDES = """(root) => { const s = [...document.querySelectorAll(root + ' .zm-side')], seen = (b) => b.getBoundingClientRect().width > 0;
  const ids = (el, f) => [...el.querySelectorAll(':scope > [data-bar]')].filter(f).map(b => b.dataset.bar);
  const m = document.querySelector(root + ' .zm-centre [data-bar]'), r = m.getBoundingClientRect();
  return {left: ids(s[0], () => true), right: ids(s[1], () => true), shownL: ids(s[0], seen), shownR: ids(s[1], seen),
          centre: m.dataset.bar, off: Math.abs(r.left + r.width / 2 - innerWidth / 2),
          menu: [...document.querySelectorAll('.wr-pop .wr-prow')].map(b => b.dataset.id)}; }"""


def _swapped():
    src = (ROOT / ORDER).read_text(encoding="utf-8")
    bad = src.replace('["menu", "chat", "bot", "lock"]', '["menu", "bot", "chat", "lock"]')
    assert bad != src, "the mutation of bar-order.js did not land"
    return (lambda url: url.split("?")[0].endswith("/" + ORDER)), \
        (lambda r: r.fulfill(status=200, content_type="text/javascript", body=bad))


def _phone(routes=()):
    with open_phone(PHONE, width=375, height=812, routes=routes) as tab:
        tab.wait_for_timeout(300)
        assert not tab._errors, tab._errors
        return tab.evaluate(_DECL), tab.evaluate(_SIDES, ".zm-dock")


def _desk(routes=(), back_to_eye=False):
    with open_phone(DESK, width=1280, height=800, routes=routes) as tab:
        tab.wait_for_function("() => !!document.querySelector('#wrail .zm-centre [data-ctl=\"mic\"]')", timeout=5000)
        tab.click("#wrail [data-bar=menu]")
        decl, got = tab.evaluate(_DECL), tab.evaluate(_SIDES, "#wrail")
        eye = None
        if back_to_eye:
            tab.evaluate("() => window.__store.setOrbDock('eye')")
            tab.wait_for_timeout(100)
            eye = tab.evaluate("() => [...document.querySelectorAll('#orbwrap .orbctl > button')].map(b => b.dataset.ctl)")
        assert not tab._errors, tab._errors
        return decl, got, eye


def test_the_phone_dock_is_the_declared_order():
    decl, got = _phone()
    assert got["left"] == decl["left"] and got["right"] == decl["right"] and got["centre"] == decl["centre"], (decl, got)
    narrow = lambda side: [i for i in decl[side] if i not in decl["wide"]]   # noqa: E731
    assert got["shownL"] == narrow("left") and got["shownR"] == narrow("right"), f"a narrow dock hides the wide-only: {got}"


def test_the_desktop_bar_is_the_same_dock_wide_with_the_mic_at_the_centre():
    decl, got, eye = _desk(back_to_eye=True)
    want = lambda side: [i for i in decl[side] if i != "uilock"]   # noqa: E731 — the screen lock is the phone's alone
    assert got["left"] == want("left") and got["right"] == want("right"), (decl, got)
    assert got["shownL"] == want("left") and got["shownR"] == want("right"), f"a wide dock shows the wide-only: {got}"
    assert got["centre"] == decl["centre"] and got["off"] <= 1, f"the mic sits at the true centre: {got}"
    assert max(len(got["left"]), len(got["right"])) <= decl["max"], got
    assert {"face", "settings", "voice", "connectors", "devices", "feedback", "cap", "hide", "show", "compact", "fit"} \
        <= set(got["menu"]), got["menu"]
    assert not {"cam", "lock"} & set(got["menu"]), f"a switch the dock shows is not repeated in the ☰: {got['menu']}"
    assert eye == ["tobar", "mic", "spk", "cam", "pwr", "cap", "chat", "bot", "lock"], eye


def test_the_disarm_a_changed_order_moves_both_shells():
    route = _swapped()
    _, phone = _phone(routes=[route])
    _, desk, _ = _desk(routes=[route])
    assert phone["left"] == ["menu", "bot", "chat", "lock"], f"the phone did not follow the declaration: {phone}"
    assert desk["left"] == ["menu", "bot", "chat", "lock"], f"the desktop did not follow the declaration: {desk}"


def test_both_shells_mount_the_one_dock_and_read_the_one_menu():
    dock = (ROOT / "frontend/app/components/Dock.js").read_text(encoding="utf-8")
    assert "lib/bar-order.js" in dock and "barSides(" in dock, "the dock seats its controls from the declaration"
    for rel in ("frontend/mobile/app/shell/DockBar.js", "frontend/app/components/WidgetRail.js"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "components/Dock.js" in src or "./Dock.js" in src, f"{rel} must mount the one dock"
        assert "zm-mic" not in src and "openMicHere" not in src, f"{rel} must not draw a mic of its own"
    for rel in ("frontend/mobile/app/shell/MenuSheet.js", "frontend/app/components/BarMenu.js"):
        assert "lib/menu-def.js" in (ROOT / rel).read_text(encoding="utf-8"), f"{rel} must read the one ☰"
