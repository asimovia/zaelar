"""ONE veil, one face at a time, and one press that activates everything here (V2-881). Rendered.

The operator (2026-11-11), measured on his agent: with it asleep he pressed ⏻ — the sleep veil lifted, a SECOND veil
appeared saying «the agent is stopped», and he had to press ⏻ again. There were two components (DormantVeil for the
engine asleep / the voice elsewhere, PowerVeil for stopped / in transit). Now `components/Veil.js` is the only one:
  * one face, by priority — stopped by him (`off`, and `pausing` on its way there) over asleep (`sleep`), asleep over
    `starting`, and `moved` (the voice on another screen) only when nothing else applies;
  * its button does it all in one gesture, on the screen where it was pressed: wake the engine (`reactivate`),
    and once the stream answered switch the agent on (`setPower`) and bring the voice here (`claimVoice`);
  * the stopped face shades the cards under the rail, the top bar and the orb; the black faces cover everything.

The doors are served as recording stubs, so the test clicks the REAL button of the REAL component and reads which
doors were called and in what order. Disarm (in this file): Veil.js served without its `setPower` call — the press
check must fail. The test asserts the mutation landed before measuring.
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests import layers
from tests.waiting import until_sync

ENGINE = Path(__file__).resolve().parents[4]
FRONT = ENGINE / "frontend"
VEIL = FRONT / "app/components/Veil.js"
SHARED_CSS = FRONT / "app/core/shared-surfaces.css"
_EN = json.loads((ENGINE / "i18n/genesis/en/ui.json").read_text(encoding="utf-8"))
POWER_DOOR = "await setPower(false, where);"
#: The layers over every surface, in their stacking order — declared once in core/shared-surfaces.css (tests/layers.py).
ABOVE = ("veil", "lock-veil", "lock", "tip", "feedback")

STUBS = {
    "**/services/presence.js*": "export function reactivate() { (window.__doors ||= []).push('wake'); }",
    "**/services/power.js*": "export function setPower(off, where) { (window.__doors ||= []).push('power:' + off + ':' + where);"
                             " return Promise.resolve(); }",
    "**/services/session.js*": "export async function claimVoice(where) { (window.__doors ||= []).push('voice:' + where);"
                               " return true; }",
}


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def browser_and_port():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until_sync(lambda: _listening(port), "the static server to accept connections", timeout_s=10)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            yield b, port
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


def _serve(body: str):
    return lambda route: route.fulfill(status=200, content_type="text/javascript", body=body)


def _page(browser, port, veil_src: str | None = None):
    pg = browser.new_page(viewport={"width": 1280, "height": 800})
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
    pg.route("**/api/i18n/bundle/*", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps({"strings": _EN})))
    for pattern, body in STUBS.items():
        pg.route(pattern, _serve(body))
    if veil_src is not None:
        pg.route("**/components/Veil.js*", lambda r: r.fulfill(status=200, content_type="text/javascript", body=veil_src))
    pg.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
    pg.evaluate("""async () => {
        localStorage.clear();
        for (const h of ['/frontend/app/core/palette.css', '/frontend/app/core/shared-surfaces.css']) {
          const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = h; document.head.append(l); }
        const i18n = await import('/frontend/app/core/i18n.js?v=1');
        await i18n.loadBundle('en'); if (i18n.applyLang) await i18n.applyLang('en');
        window.__store = await import('/frontend/app/core/store.js?v=2');
        const v = await import('/frontend/app/components/Veil.js?v=1');
        document.body.append(v.Veil());
        window.__store.setBootReady(true);
    }""")
    pg._errors = errors
    return pg


FACE = """() => { const v = document.querySelector('.zv'); const btn = v.querySelector('.zv-btn.primary');
  return { cls: v.className, title: v.querySelector('.zv-title').textContent, btn: btn.textContent,
           shown: getComputedStyle(v).display !== 'none', doors: window.__doors || [] }; }"""


def _press_while_asleep_and_stopped(pg):
    """His case: the agent stopped AND the engine asleep AND the voice elsewhere — every face at once."""
    pg.evaluate("""() => { const s = window.__store;
        s.setPowerOff(true); s.setDormant({ face: 'sleep', waking: false }); s.setRemoteHeld(true); }""")
    f = pg.evaluate(FACE)
    assert f["shown"] and " off" in f["cls"], f"stopped by him wins over asleep and moved: {f}"
    assert f["title"] == _EN["veil.off_title"], f
    pg.click(".zv .zv-btn.primary")
    pg.wait_for_timeout(150)
    early = pg.evaluate(FACE)["doors"]
    pg.evaluate("() => window.__store.setDormant({ face: '', waking: false })")   # the stream answered: awake
    until_sync(lambda: len(pg.evaluate(FACE)["doors"]) >= 3, "the press to reach every door", timeout_s=2)
    return early, pg.evaluate(FACE)["doors"]


def test_one_press_wakes_switches_on_and_brings_the_voice_here(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    early, doors = _press_while_asleep_and_stopped(pg)
    assert early == ["wake"], f"a sleeping engine is woken first, and nothing is sent to it before it answers: {early}"
    assert doors == ["wake", "power:false:veil", "voice:veil"], f"one press, three doors, in order: {doors}"
    assert not pg._errors, pg._errors
    pg.close()


def test_a_press_that_drops_a_door_is_caught(browser_and_port):
    src = VEIL.read_text(encoding="utf-8")
    assert POWER_DOOR in src, "the door this disarm drops is gone — update the disarm"
    disarmed = src.replace(POWER_DOOR, "")
    assert POWER_DOOR not in disarmed
    b, port = browser_and_port
    pg = _page(b, port, veil_src=disarmed)
    pg.evaluate("""() => { const s = window.__store;
        s.setPowerOff(true); s.setDormant({ face: 'sleep', waking: false }); }""")
    pg.click(".zv .zv-btn.primary")
    pg.evaluate("() => window.__store.setDormant({ face: '', waking: false })")
    pg.wait_for_timeout(400)
    doors = pg.evaluate(FACE)["doors"]
    assert doors != ["wake", "power:false:veil", "voice:veil"], f"the disarm stayed green: {doors}"
    pg.close()


def test_one_face_at_a_time_by_priority(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    seq = pg.evaluate("""() => { const s = window.__store, out = [];
        const face = () => { const v = document.querySelector('.zv');
          return v.classList.contains('on') ? [...v.classList].filter(c => c !== 'zv' && c !== 'on').join(' ') : ''; };
        s.setDormant({ face: 'sleep', waking: false }); s.setRemoteHeld(true); s.setPowerOff(true); out.push(face());
        s.setPowerOff(false); out.push(face());
        s.setDormant({ face: '', waking: false }); out.push(face());
        document.querySelectorAll('.zv .zv-btn')[1].click(); out.push(face());
        s.setRemoteHeld(false); out.push(face());
        return out; }""")
    assert seq == ["off", "sleep", "moved", "", ""], f"off > sleep > moved, «continue here with text» lifts it: {seq}"
    assert pg.evaluate("() => document.querySelectorAll('.zv').length") == 1
    pg.close()


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_pure_face_function():
    src = VEIL.read_text(encoding="utf-8")
    fn = src[src.index("export function veilFace"):src.index("/** Resolves once the engine is awake")]
    script = fn.replace("export function", "function") + """
const S = { face: "sleep" }, N = { face: "" };
const cases = [
  [["off", S, true, true, false], "off"], [["pausing", S, true, true, false], "pausing"],
  [["live", S, true, true, false], "sleep"], [["starting", S, false, true, false], "sleep"],
  [["starting", N, false, true, false], "starting"], [["starting", N, false, false, false], ""],
  [["remote", N, true, true, false], "moved"], [["remote", N, true, true, true], ""],
  [["live", N, false, true, false], ""], [["stalled", N, false, true, false], ""],
  [["live", { face: "connecting" }, true, true, false], "connecting"], [["off", { face: "connecting" }, false, true, false], "off"]];
for (const [args, want] of cases) { const got = veilFace(...args);
  if (got !== want) { console.error(JSON.stringify(args), got, want); process.exit(1); } }
"""
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def _z(src: str, selector: str) -> int:
    m = re.search(re.escape(selector) + r"\{[^}]*?(z-index:[^;}]+)", src)
    assert m, f"no z-index for {selector}"
    return layers.z_indexes(m.group(1))[0][0]


#: The REAL rules of the layers over every surface, bottom to top: (layer, sheet, selector).
SURFACES = (("veil", SHARED_CSS, ".zv.sleep,.zv.moved,.zv.connecting"),
            ("lock-veil", FRONT / "app/core/dock.css", ".zm-uilock-veil"),
            ("lock", FRONT / "app/core/dock.css", ".zm-dock.zm-locked"),
            ("tip", FRONT / "app/core/dock.css", ".zm-tip"),
            ("feedback", FRONT / "app/styles.css", ".fw-wrap"))


def _stacking(served: dict | None = None) -> list[tuple[str, str, int, str | None]]:
    """What each real rule paints at (`served`: a sheet's text in place of the file's, for a disarm)."""
    served = served or {}
    return [(layer, sel, *layers.rule_z(served.get(path) or path.read_text(encoding="utf-8"), sel))
            for layer, path, sel in SURFACES]


def _assert_stacks(rows):
    for layer, sel, _z_, name in rows:
        assert name == layer, f"{sel} must sit on its own declared layer --z-{layer}, not {name or 'a literal'}"
    zs = [z for _, _, z, _ in rows]
    assert all(a < b for a, b in zip(zs, zs[1:])), f"the real rules must stack strictly: {rows}"


def test_the_layers_over_every_surface_are_declared_once_in_their_order():
    d = layers.declared()
    assert tuple(d) == ABOVE == tuple(layer for layer, _, _ in SURFACES), f"core/shared-surfaces.css declares {tuple(d)}"
    _assert_stacks(_stacking())


@pytest.mark.parametrize("sel, to", [(".zm-uilock-veil", "z-index: 99999"),             # the lock under the veil
                                     (".zm-dock.zm-locked", "z-index: var(--z-feedback)")])   # the locked dock ties feedback
def test_disarm_a_real_rule_out_of_its_place_is_red_with_the_declaration_untouched(sel, to):
    dock = FRONT / "app/core/dock.css"
    src = dock.read_text(encoding="utf-8")
    m = re.search(re.escape(sel) + r"\s*\{[^}]*?(z-index\s*:[^;}]+)", src)
    assert m, "the rule this disarm moves is gone — update the disarm"
    served = src[:m.start(1)] + to + src[m.end(1):]
    with pytest.raises(AssertionError):
        _assert_stacks(_stacking({dock: served}))


def test_the_stopped_face_leaves_the_rail_and_the_orb_above_and_the_black_faces_cover_everything():
    shared = SHARED_CSS.read_text(encoding="utf-8")
    css = (FRONT / "app/styles.css").read_text(encoding="utf-8")
    shaded, black = _z(shared, ".zv"), _z(shared, ".zv.sleep,.zv.moved,.zv.connecting")
    stage = _z((FRONT / "app/widgets/desktop.js").read_text(encoding="utf-8"), ".hb-stage")
    rail = _z((FRONT / "app/components/WidgetRail.js").read_text(encoding="utf-8"), "#wrail")
    assert black == layers.declared()["veil"], "the black faces are the declared veil layer"
    assert stage < shaded < rail < _z(css, ".orbwrap") and shaded < _z(css, ".trw")
    assert "body:has(.zv.on.sleep,.zv.on.moved,.zv.on.connecting) #desk{transform:none;z-index:var(--z-veil)}" in shared, \
        "a black face lifts #desk (where the veil lives on the desktop) above everything"
    for p in [*FRONT.joinpath("app").rglob("*.css"), *FRONT.joinpath("app").rglob("*.js"),
              *FRONT.joinpath("mobile").rglob("*.css"), *FRONT.joinpath("mobile").rglob("*.js")]:
        for z, name in layers.z_indexes(p.read_text(encoding="utf-8", errors="ignore")):
            assert name or z < black, f"{p} has a layer at z-index {z}, above the black veil ({black}): declare it"


def test_disarm_a_number_above_the_veil_outside_the_declaration_is_red():
    black = layers.declared()["veil"]
    dock = (FRONT / "app/core/dock.css").read_text(encoding="utf-8")
    assert "z-index: var(--z-tip)" in dock, "the rule this disarm moves is gone — update the disarm"
    served = dock.replace("z-index: var(--z-tip)", "z-index: 100952")   # the tip's number back in its own rule
    assert [z for z, name in layers.z_indexes(served) if not name and z >= black], "the disarm stayed green"


def test_both_shells_mount_the_one_veil_and_the_two_old_ones_are_gone():
    desk = (FRONT / "app/core/system-surfaces.js").read_text(encoding="utf-8")
    phone = (FRONT / "mobile/app/shell/mobile-surfaces.js").read_text(encoding="utf-8")
    assert re.search(r'id: "veil",\s*comp: Veil,\s*target: "desk"', desk)
    assert re.search(r'id: "veil",\s*comp: Veil,\s*target: "body".*shared: true', phone)
    for gone in ("DormantVeil", "PowerVeil"):
        assert not (FRONT / f"app/components/{gone}.js").exists()
        assert gone not in desk and gone not in phone
    assert ".power-veil" not in (FRONT / "app/styles.css").read_text(encoding="utf-8")
    assert ".dz-" not in SHARED_CSS.read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", ["en", "es"])
def test_every_line_of_the_veil_is_in_the_ui_pack(lang):
    pack = json.loads((ENGINE / f"i18n/genesis/{lang}/ui.json").read_text(encoding="utf-8"))
    used = set(re.findall(r'"((?:veil|dormant)\.[a-z_]+)"', VEIL.read_text(encoding="utf-8")))
    assert len(used) >= 13, used
    missing = sorted(k for k in used if not pack.get(k))
    assert not missing, missing


def test_the_sleep_face_is_a_blurred_veil_with_zs_and_one_click_wakes_it(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    pg.evaluate("() => window.__store.setDormant({ face: 'sleep', waking: false })")
    st = pg.evaluate("""() => { const v = document.querySelector('.zv');
        return { blur: getComputedStyle(v).backdropFilter, zs: v.querySelectorAll('.zv-zs span').length,
                 title: v.querySelector('.zv-title').textContent, shown: getComputedStyle(v).display !== 'none' }; }""")
    assert st["shown"] and "blur" in st["blur"] and st["zs"] == 3, st
    assert st["title"] == _EN["dormant.sleeping"] == "Sleeping", st
    pg.mouse.click(40, 40)    # anywhere on the screen, not only the button
    until_sync(lambda: pg.evaluate("() => window.__doors || []")[:1] == ["wake"], "the click to wake the engine", timeout_s=2)
    pg.close()


def test_asleep_plain_speech_does_nothing_and_the_assistants_name_wakes_it(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port)
    pg.evaluate("""async () => { window.__store.setAssistantName('Pepa');
        window.__wk = await import('/frontend/app/services/wakeword.js?v=1');
        window.__store.setDormant({ face: 'sleep', waking: false }); }""")
    pg.evaluate("() => { window.__wk.offer('what is the weather like today'); window.__wk.offer('good night everybody'); }")
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => window.__doors || []") == [], "plain speech must not wake it"
    pg.evaluate("() => window.__wk.offer('hey Pepa wake up')")
    until_sync(lambda: pg.evaluate("() => window.__doors || []")[:1] == ["wake"], "the name to run the click's wake path", timeout_s=2)
    pg.close()


def test_moving_the_mouse_wakes_a_sleeping_screen_and_a_still_one_does_not(browser_and_port):
    """Operator, 2026-11-19: asleep, moving the mouse over the screen wakes it. Only real movement: a still pointer
    re-sent by the browser when the veil appears under it is nobody. And a wake by moving never takes the voice from
    another screen that holds it."""
    b, port = browser_and_port
    pg = _page(b, port)
    pg.mouse.move(300, 300)
    pg.evaluate("() => window.__store.setDormant({ face: 'sleep', waking: false })")
    pg.mouse.move(305, 303)
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => window.__doors || []") == [], "a jiggle under 24 px wakes nothing"
    pg.mouse.move(420, 380, steps=6)
    until_sync(lambda: pg.evaluate("() => window.__doors || []")[:1] == ["wake"], "the move to wake it", timeout_s=2)
    pg.evaluate("() => { window.__store.setRemoteHeld(true); window.__store.setDormant({ face: '', waking: false }); }")
    until_sync(lambda: len(pg.evaluate("() => window.__doors || []")) >= 2, "the agent switched on", timeout_s=2)
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => window.__doors") == ["wake", "power:false:move"], \
        "a wake by moving switches the agent on but leaves the voice where another screen holds it"
    assert not pg._errors, pg._errors
    pg.close()


def test_waking_and_connecting_cover_the_screen_with_a_loader_and_nothing_to_press(browser_and_port):
    """Never an open screen that is neither listening, speaking nor working (operator, 2026-11-19)."""
    b, port = browser_and_port
    pg = _page(b, port)
    read = """() => { const v = document.querySelector('.zv');
        return { cls: v.className, shown: getComputedStyle(v).display !== 'none',
                 spin: getComputedStyle(v.querySelector('.zv-spin')).display !== 'none',
                 zs: getComputedStyle(v.querySelector('.zv-zs')).display !== 'none',
                 btn: getComputedStyle(v.querySelector('.zv-btn.primary')).display !== 'none',
                 title: v.querySelector('.zv-title').textContent }; }"""
    pg.evaluate("() => window.__store.setDormant({ face: 'sleep', waking: false })")
    asleep = pg.evaluate(read)
    assert asleep["shown"] and asleep["zs"] and asleep["btn"] and not asleep["spin"], asleep
    pg.evaluate("() => window.__store.setDormant({ face: 'sleep', waking: true })")
    waking = pg.evaluate(read)
    assert waking["shown"] and waking["spin"] and not waking["zs"], f"waking: the loader replaces the Zs: {waking}"
    pg.evaluate("() => window.__store.setDormant({ face: 'connecting', waking: true })")
    conn = pg.evaluate(read)
    assert conn["shown"] and conn["spin"] and not conn["btn"], conn
    assert conn["title"] == _EN["veil.connecting"], conn
    pg.evaluate("() => window.__store.setDormant({ face: '', waking: false })")
    assert not pg.evaluate(read)["shown"], "the stream answered: the screen is free"
    assert not pg._errors, pg._errors
    pg.close()
