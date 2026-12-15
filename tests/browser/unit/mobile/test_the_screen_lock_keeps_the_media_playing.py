"""The phone's screen lock: the screen stays lit, touches do nothing, the media keeps playing (INI-090 S6.5).

Behind a locked OS screen the platform and the video players stop playback, so the shell has its own lock: the dock's
padlock, held 1 s, puts a transparent veil over every surface; held 1 s again it lifts it. A short press does nothing
but say how. «Only my voice», whose place in the dock the padlock took, is a quick switch at the ☰ page's foot.

RENDERED: the real DockBar, MenuSheet and the veil from `shell/mobile-surfaces.js`, the real stylesheets, in Chromium at
393×852 with touch, in Spanish. Pinned:
  · a short press does not lock; a 1 s hold locks; a 1 s hold again unlocks;
  · locked, a tap on a control beneath (a probe button, the dock's mic) reaches nothing — the padlock still does;
  · the lock survives a re-render (a second dock mounted reads it locked), and ⏻ off unlocks;
  · the dock no longer carries «only my voice»; the ☰ page does, last of its quick switches;
  · every new string is in both bundles.
Disarm: the veil and the window guard served inert → the probe's click lands while «locked» → red.
"""
from __future__ import annotations

from pathlib import Path

from tests.browser.unit.mobile.phone_page import PACK, open_phone, shot

ROOT = Path(__file__).resolve().parents[4]

SETUP = """
  localStorage.setItem('hb_power_off', '0');
  const { DockBar } = await import('/frontend/mobile/app/shell/DockBar.js?v=5');
  document.body.append(DockBar());
  const { MenuSheet } = await import('/frontend/mobile/app/shell/MenuSheet.js?v=2');
  document.body.append(MenuSheet());
  window.__ui = await import('/frontend/mobile/app/shell/ui-lock.js?v=1');
  document.body.append(window.__ui.UiLockOverlay());
  window.__store.setPowerOff(false);
  window.__hits = 0;
  const probe = document.createElement('button'); probe.id = 'probe'; probe.textContent = 'probe';
  Object.assign(probe.style, {position: 'fixed', left: '20px', top: '120px', width: '160px', height: '60px', zIndex: '50'});
  probe.addEventListener('click', () => { window.__hits++; });
  document.body.append(probe);
"""

KEY = ".zm-dock [data-ctl='uilock']"


def _centre(pg, sel: str) -> tuple[float, float]:
    r = pg.evaluate("(s) => { const b = document.querySelector(s).getBoundingClientRect();"
                    " return [b.left + b.width / 2, b.top + b.height / 2]; }", sel)
    return r[0], r[1]


def _press(pg, ms: int) -> None:
    x, y = _centre(pg, KEY)
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.wait_for_timeout(ms)
    pg.mouse.up()
    pg.wait_for_timeout(60)


def _locked(pg) -> bool:
    return pg.evaluate("() => window.__ui.uiLocked()")


def _tap(pg, sel: str) -> None:
    x, y = _centre(pg, sel)
    pg.mouse.click(x, y)
    pg.wait_for_timeout(40)


def test_the_padlock_locks_on_a_one_second_hold_and_swallows_every_touch():
    with open_phone(SETUP) as pg:
        pg.wait_for_timeout(200)
        _tap(pg, "#probe")
        assert pg.evaluate("() => window.__hits") == 1, "unlocked, a tap must land"

        _press(pg, 250)                                   # a short press: only the hint
        assert _locked(pg) is False, "a short press locked the screen"
        assert pg.evaluate("() => document.querySelector('.zm-tip').textContent") == PACK["es"]["mobile.uilock_hold_lock"]

        _press(pg, 1150)                                  # held 1 s: locked
        assert _locked(pg) is True, "a 1 s hold did not lock"
        shot(pg, "screen-locked")
        key = pg.evaluate("(s) => { const b = document.querySelector(s);"
                          " return [b.getAttribute('aria-pressed'), b.getAttribute('aria-label')]; }", KEY)
        assert key == ["true", PACK["es"]["mobile.uilock_on"]], key
        assert pg.evaluate("() => getComputedStyle(document.querySelector('.zm-uilock-veil')).display") == "block"

        _tap(pg, "#probe")
        assert pg.evaluate("() => window.__hits") == 1, "locked, a tap on the page beneath landed"
        mic0 = pg.evaluate("() => window.__store.micMuted()")
        _tap(pg, ".zm-dock [data-ctl='mic']")
        assert pg.evaluate("() => window.__store.micMuted()") == mic0, "locked, the dock's mic still answered"

        # a re-render of the dock reads the lock as it is
        assert pg.evaluate("""async () => { const { DockBar } = await import('/frontend/mobile/app/shell/DockBar.js?v=5');
            const d = DockBar(); document.body.append(d);
            const on = d.querySelector('[data-ctl=uilock]').getAttribute('aria-pressed'); d.remove(); return on; }""") == "true"

        _press(pg, 1150)                                  # held 1 s again: unlocked
        assert _locked(pg) is False, "a second 1 s hold did not unlock"
        _tap(pg, "#probe")
        assert pg.evaluate("() => window.__hits") == 2, "unlocked again, the tap must land"
        assert not pg._errors, pg._errors


def test_power_off_unlocks_and_a_stopped_agent_is_not_locked():
    with open_phone(SETUP) as pg:
        pg.wait_for_timeout(200)
        _press(pg, 1150)
        assert _locked(pg) is True
        pg.evaluate("() => window.__store.setPowerOff(true)")
        pg.wait_for_timeout(50)
        assert _locked(pg) is False, "⏻ off left the screen locked"
        _press(pg, 1150)
        assert _locked(pg) is False, "a stopped agent has nothing to keep playing: no lock"
        assert pg.evaluate("() => document.querySelector('.zm-tip').textContent") == PACK["es"]["mobile.uilock_needs_agent"]


def test_only_my_voice_lives_in_the_menu_not_in_the_dock():
    """On a phone-wide dock «only my voice» is a ☰ quick switch; the dock keeps its button for a wide container, hidden
    here (the one dock both shells mount, `components/Dock.js`)."""
    with open_phone(SETUP) as pg:
        pg.wait_for_timeout(200)
        got = pg.evaluate("""() => ({
            dock: (document.querySelector('.zm-dock [data-ctl=lock]') || {getBoundingClientRect: () => ({width: 0})}).getBoundingClientRect().width > 0,
            quick: [...document.querySelectorAll('.zm-quick [data-ctl]')].map(b => b.dataset.ctl),
            title: (document.querySelector('.zm-quick [data-ctl=lock] b') || {}).textContent })""")
        assert got["dock"] is False, "«only my voice» is still a dock button"
        assert got["quick"] == ["cam", "lock"], f"«only my voice» goes last in the quick switches: {got}"
        assert got["title"] == PACK["es"]["mobile.voice_lock_switch"]


def test_every_new_string_is_in_both_bundles():
    keys = ["mobile.voice_lock_switch", "mobile.uilock_on", "mobile.uilock_off", "mobile.uilock_hold_lock",
            "mobile.uilock_hold_unlock", "mobile.uilock_needs_agent"]
    for lang in ("es", "en"):
        missing = [k for k in keys if not PACK[lang].get(k, "").strip()]
        assert not missing, f"{lang}: {missing}"
        assert not any(w in PACK[lang][k].lower() for k in keys for w in (" app", "card", "tarjeta")), lang


def _inert(src: str) -> str:
    return (src.replace("if (!locked() || isKey(e.target)) return;", "return;")
               .replace('"zm-uilock-veil" + (locked() ? " on" : "")', '"zm-uilock-veil"'))


def test_the_disarm_an_inert_veil_lets_the_tap_through():
    rel = "frontend/mobile/app/shell/ui-lock.js"
    src = (ROOT / rel).read_text(encoding="utf-8")
    assert _inert(src) != src, "the disarm did not land"
    route = ((lambda url: url.split("?")[0].endswith("/" + rel)),
             (lambda r: r.fulfill(status=200, content_type="text/javascript", body=_inert(src))))
    with open_phone(SETUP, routes=[route]) as pg:
        pg.wait_for_timeout(200)
        _press(pg, 1150)
        assert _locked(pg) is True
        _tap(pg, "#probe")
        assert pg.evaluate("() => window.__hits") == 1, "with the veil disarmed the tap lands — the check above sees it"
