"""ONE dock, mounted by both shells (operator, 2026-12-15: «déjalo igual que mobile, con su círculo… mismos efectos y
comportamientos»; the class: one control surface with two implementations that drifted). `components/Dock.js` draws the
mic in its raised circle, the ⏻ that rises over it, the speaker beside it and the declared switches; the phone
(`DockBar.js`) and the desktop (`WidgetRail.js`) only lend it what is theirs. RENDERED: the real DockBar at 390 px and
the real WidgetRail at 1280 px:
  · both pages carry the same dock — the same element tree under `.zm-dock`, the same mic, the same ⏻ over it after a mute;
  · EVERY dock control says on or off the same way — lilac when on, grey when off, `aria-pressed` agreeing — and a
    press of each switch flips both;
  · the container decides: the wide desk shows the camera and «only my voice» in the dock and its ☰ does not repeat
    them; the 390 px phone keeps them in its ☰.
Disarm: the dock's sheet served without its on colour → on and off look the same → red. The first test was seen red
on the tree before the one dock (the desk's bar drew its own mic: no `.zm-dock` on the desk).
"""
from __future__ import annotations

from pathlib import Path

from tests.browser.unit.mobile.phone_page import open_phone
from tests.browser.unit.voice.test_four_a_side_around_the_orb import DESK, PHONE

ROOT = Path(__file__).resolve().parents[4]

#: The dock's own skeleton: its zones and the controls it seats itself, whichever shell mounted it.
_SHAPE = """() => { const d = document.querySelector('.zm-dock');
  return d && { zones: [...d.children].map(e => e.className.split(' ')[0]),
    centre: [...d.querySelector('.zm-centre').children].map(e => e.className.split(' ').filter(c => c.startsWith('zm-'))
      .filter(c => !['zm-ic', 'zm-hide', 'zm-thinks'].includes(c))[0]),
    seats: [...d.querySelectorAll('.zm-side > [data-bar]')].map(b => b.dataset.bar) }; }"""

#: Every control the dock shows now, with what it says about itself.
_STATES = """() => { const probe = (v) => { const e = document.createElement('i'); e.style.color = `var(${v})`;
    document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; };
  const lilac = probe('--hb-accent'), grey = probe('--hb-muted-2');
  return [...document.querySelectorAll('.zm-dock .zm-side > button, .zm-dock .zm-centre > .zm-mic')]
    .filter(b => b.getBoundingClientRect().width > 0).map(b => { const c = getComputedStyle(b).color;
      return { id: b.dataset.bar, on: b.classList.contains('on'), off: b.classList.contains('off'),
               look: c === lilac ? 'lilac' : c === grey ? 'grey' : c, pressed: b.getAttribute('aria-pressed') }; }); }"""


def _served(rel: str, old: str, new: str, kind: str = "text/javascript"):
    src = (ROOT / rel).read_text(encoding="utf-8")
    bad = src.replace(old, new)
    assert bad != src, f"the mutation of {rel} did not land"
    return ((lambda url: url.split("?")[0].endswith("/" + rel)),
            (lambda r: r.fulfill(status=200, content_type=kind, body=bad)))


def _read(setup, width, routes=(), menu="[data-bar=menu]"):
    with open_phone(setup, width=width, height=820, routes=routes) as pg:
        pg.wait_for_function("() => !!document.querySelector('.zm-dock .zm-mic')", timeout=5000)
        pg.wait_for_timeout(200)
        out = {"shape": pg.evaluate(_SHAPE), "states": pg.evaluate(_STATES)}
        flips = {}
        for sw in ("cam", "bot"):   # the 🔊 is lilac only with the voice coming out HERE; «only my voice» teaches first
            sel = f".zm-dock [data-bar={sw}]"
            if not pg.evaluate(f"() => {{ const b = document.querySelector('{sel}'); return !!b && b.getBoundingClientRect().width > 0; }}"):
                continue
            before = pg.evaluate(f"() => document.querySelector('{sel}').classList.contains('on')")
            pg.evaluate(f"() => document.querySelector('{sel}').click()")
            pg.wait_for_timeout(250)
            after = [s for s in pg.evaluate(_STATES) if s["id"] == sw][0]
            flips[sw] = (before, after)
        out["flips"] = flips
        pg.click(f".zm-dock {menu}")
        pg.wait_for_timeout(200)
        out["menu"] = pg.evaluate("""() => [...document.querySelectorAll('.wr-pop.open [data-id], [data-page=menu] [data-id]')]
          .filter(e => e.getBoundingClientRect().width > 0).map(e => e.dataset.id)""")
        out["build_last"] = pg.evaluate("""() => { const p = document.querySelector('.wr-pop.open, [data-page=menu]');
          const v = p && p.querySelector('.hb-ver'); return !!v && [...p.querySelectorAll('[data-id], .hb-ver')].pop() === v; }""")
        assert not pg._errors, pg._errors
        return out


def _phone(routes=()):
    return _read(PHONE, 390, routes)


def _desk(routes=()):
    return _read(DESK, 1280, routes)


def test_both_shells_mount_the_same_dock():
    phone, desk = _phone(), _desk()
    assert phone["shape"]["zones"] == desk["shape"]["zones"], (phone["shape"], desk["shape"])
    assert phone["shape"]["centre"] == desk["shape"]["centre"], f"the same mic, ⏻ and notes at the centre: {phone['shape']} {desk['shape']}"
    assert "zm-popoff" in desk["shape"]["centre"] and "zm-mic" in desk["shape"]["centre"], desk["shape"]
    common = [i for i in phone["shape"]["seats"] if i != "uilock"]
    assert [i for i in desk["shape"]["seats"] if i in common] == common, "the declared order, seated by the one dock"


def test_every_dock_control_says_on_or_off_the_same_way():
    for shell, got in (("phone", _phone()), ("desk", _desk())):
        for s in got["states"]:
            assert s["on"] != s["off"], f"{shell}: {s['id']} is neither on nor off: {s}"
            assert s["look"] == ("lilac" if s["on"] else "grey"), f"{shell}: {s['id']} does not LOOK {('on' if s['on'] else 'off')}: {s}"
            if s["pressed"] is not None:
                assert s["pressed"] == str(s["on"]).lower(), f"{shell}: {s['id']} says otherwise to a reader: {s}"
        for sw, (before, after) in got["flips"].items():
            assert after["on"] != before and after["look"] == ("lilac" if after["on"] else "grey"), f"{shell}: {sw} did not flip: {after}"


def test_the_wide_desk_shows_the_switches_the_phone_keeps_in_its_menu():
    phone, desk = _phone(), _desk()
    seen = lambda got: {s["id"] for s in got["states"]}   # noqa: E731
    assert {"cam", "lock"} <= seen(desk), f"the wide dock shows the camera and «only my voice»: {desk['states']}"
    assert not {"cam", "lock"} & set(desk["menu"]), f"and its ☰ does not repeat them: {desk['menu']}"
    assert not {"cam", "lock"} & seen(phone), f"a 390 px dock has no room for them: {phone['states']}"
    assert {"cam", "lock"} <= set(phone["menu"]), f"the phone keeps them in its ☰: {phone['menu']}"
    assert "cap" in desk["menu"] and "cap" not in phone["menu"], "captions are the desk's alone, declared once (menu-def ONLY)"


def test_the_one_menu_is_in_the_phones_order_on_both_with_the_build_last():
    phone, desk = _phone(), _desk()
    both = [i for i in desk["menu"] if i in phone["menu"]]
    assert both == [i for i in phone["menu"] if i in desk["menu"]] and len(both) >= 5, (phone["menu"], desk["menu"])
    assert desk["menu"].index("feedback") < desk["menu"].index("hide"), f"the foot before the desk's own rows: {desk['menu']}"
    assert phone["build_last"] and desk["build_last"], "the build is the last line of both"
    assert "pwr" not in phone["menu"] + desk["menu"], "power is the dock's, never a row"


def test_disarm_a_dock_without_its_on_colour_is_red():
    route = _served("frontend/app/core/dock.css", ".zm-ic.on { color: var(--hb-accent); }", "", "text/css")
    got = _desk(routes=[route])
    seen = got["states"] + [after for _, after in got["flips"].values()]   # the camera is on before or after its press
    assert any(s["on"] and s["look"] != "lilac" for s in seen), f"disarmed, an on control must stop looking on: {seen}"



def test_a_mouse_reads_the_name_as_a_tooltip_and_its_press_says_nothing():
    """The long press that names a control on a touch screen is the pointer's tooltip on a desk; a mouse held down on a
    control never raises the touch tip. Disarm: the hover handler removed → no tooltip → red."""
    def probe(routes=()):
        with open_phone(DESK, width=1280, height=820, routes=routes) as pg:
            pg.wait_for_function("() => !!document.querySelector('#wrail .zm-mic')", timeout=5000)
            pg.hover("#wrail [data-bar=spk]")
            title = pg.evaluate("() => { const b = document.querySelector('#wrail [data-bar=spk]');"
                                " return [b.title, b.getAttribute('aria-label')]; }")
            pg.mouse.down(); pg.wait_for_timeout(700)
            tip = pg.evaluate("() => [...document.querySelectorAll('.zm-tip')].some(t => t.classList.contains('show'))")
            pg.mouse.up()
            return title, tip
    (title, label), tip = probe()
    assert title and title == label, (title, label)
    assert not tip, "a mouse held down does not raise the touch tip"
    route = _served("frontend/app/components/Dock.js", "onPointerover: named,", "")
    (title, _), _ = probe([route])
    assert not title, "disarmed, the hover names nothing"
