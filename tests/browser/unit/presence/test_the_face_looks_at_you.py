"""«Look at me» (V2-928 T10, node 4.570): the agent's face turns toward the person in front of the camera — on the device.

The operator, 2026-11-17: the face follows the person as they move (left → it looks left, right → right), from the
camera on the computer and the phone, and from the AirPods' head motion inside the iPhone app; one switch each, and NO
model, API or token: an on-device detector (vendored picojs) and nothing ever leaves the page. Then, after trying it:
the camera is ON by default (a refusal turns it off once, for good), it is reachable by voice, and at the sides the
eyes swung too far — «it no longer looks at me».

What is pinned:
  1. fake detections drive the head and the eyes: a person on their left turns the face to the left, on their right to
     the right; detector jitter inside the dead band does not move the target; a lost person hands the head back to the
     idle life; a second, farther face does not steal the gaze; the AirPods' turn maps the same way (look.mjs, node);
  1b. the GEOMETRY: a person at the frame's edge is ≈31° off the camera's axis (a 62° lens), and a flat face draws a
     share of it — ≈0.19 rad (≈11°) of gaze, of which the head takes ≈0.06 rad — where the old linear gain turned the
     head alone 0.42 rad; centred draws zero sideways;
  2. with no stored choice the first face asks for the camera once; a choice by hand to keep it off is kept, and then
     it NEVER starts — with the face on and Settings ▸ Presence open;
  3. on, it starts once (video only, the front camera), a badge says so, and every off stops the tracks: the switch,
     the face hidden, the tab hidden, the badge, the voice's camera_off; a refusal turns the switch back off, says why,
     and is stored, so nothing asks again;
  4. while it runs nothing is sent anywhere: no request leaves the page's own host and none carries an image;
  5. the phone's Settings carries the camera switch at the bottom, and the AirPods switch ONLY when the native app's
     bridge (`window.ZaelarNative.headMotion`) says the device can read headphone motion — which then starts and stops
     it; Core Motion's yaw (> 0 = to the head's left) is flipped once, so a turn to his right turns the face right.

Disarms: the camera gate forced open (LookAtMe.js served with the switch read as `true`) starts the camera with the
switch off; the rig without `lookAt` keeps its head still; the camera frame read unmirrored turns the face the wrong way;
the flat share removed draws the true angle and goes past the clamp of 1b.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.browser.unit.mobile.phone_page import open_phone

ENGINE = Path(__file__).resolve().parents[4]
PRESENCE = ENGINE / "frontend/app/presence"
SCRIPT = Path(__file__).with_name("look.mjs")

# A fake front camera: a canvas stream, its gets and its track stops counted. `{stored}` = the device's record, if any.
FAKE_CAMERA_WITH = """
  localStorage.removeItem('hb_presence'); localStorage.removeItem('hb_presence_look');
  {stored}
  window.__refuse = !!window.__refuseFirst;
  window.__gum = []; window.__stopped = 0;
  navigator.mediaDevices.getUserMedia = async (c) => {
    window.__gum.push(JSON.parse(JSON.stringify(c)));
    if (window.__refuse) throw new DOMException('refused', 'NotAllowedError');
    const cv = document.createElement('canvas'); cv.width = 320; cv.height = 240;
    const g = cv.getContext('2d'); g.fillStyle = '#556'; g.fillRect(0, 0, 320, 240);
    const s = cv.captureStream(15);
    for (const tr of s.getTracks()) { const st = tr.stop.bind(tr); tr.stop = () => { window.__stopped++; st(); }; }
    return s;
  };
  window.__hidden = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => window.__hidden });
  window.__look = await import('/frontend/app/presence/look-state.js?v=1');
  window.__presence = await import('/frontend/app/presence/state.js?v=1');
"""
FAKE_CAMERA = FAKE_CAMERA_WITH.replace("{stored}", "")                          # a fresh install: nothing stored
KEPT_OFF = "localStorage.setItem('hb_presence_look', JSON.stringify({ camera: false, airpods: false }));"
FAKE_CAMERA_OFF = FAKE_CAMERA_WITH.replace("{stored}", KEPT_OFF)               # he turned it off by hand, before

MOUNT = """
  const { PresenceLayer } = await import('/frontend/app/presence/PresenceLayer.js?v=1');
  document.body.append(PresenceLayer());
  const host = document.createElement('div'); host.id = 'pz-host'; document.body.append(host);
  const { mountPresence } = await import('/frontend/app/presence/PresenceSection.js?v=1');
  mountPresence(host);
"""
DESK, DESK_OFF = FAKE_CAMERA + MOUNT, FAKE_CAMERA_OFF + MOUNT

STATE = """() => ({ gum: window.__gum.length, stopped: window.__stopped, live: window.__look.cameraLive(),
  on: window.__look.lookCamera(), badge: !!document.querySelector('.hb-cam'),
  checked: document.querySelector('.pz-cam').checked, hint: document.querySelector('.pz-cam-hint').textContent })"""


def _run(folder: Path) -> dict:
    r = subprocess.run(["node", str(SCRIPT), str(folder)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return json.loads(r.stdout.strip().splitlines()[-1])


def _follows(d: dict) -> bool:
    return (d["left"]["yaw"] < -0.02 and d["left"]["gazeX"] < -0.15 and d["right"]["yaw"] > 0.02
            and d["right"]["gazeX"] > 0.15 and d["left"]["w"] > 0.95)


def _modest(d: dict) -> bool:
    """1b: the edges draw ≈±0.19 rad (never past the 0.2 clamp), centred draws 0, and the head stays well under 0.42."""
    e = d["edge"]
    return (-0.2 <= e["theirLeft"]["x"] < -0.15 and 0.15 < e["theirRight"]["x"] <= 0.2 and e["centre"]["x"] == 0
            and abs(d["edgeRig"]["yaw"]) < 0.15 and d["edgeRig"]["gazeX"] < -0.2)   # the idle glances keep 30 % of the eyes


node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@node
def test_a_fake_detection_turns_the_head_toward_the_person():
    d = _run(PRESENCE)
    assert _follows(d), f"the face must look left at a person on their left and right on their right: {d}"
    assert 0.52 < d["edge"]["trueYaw"] < 0.56 and 0.45 < d["edge"]["dist"] < 0.6, f"the pinhole geometry moved: {d}"
    assert _modest(d), f"at the frame's edge the gaze must be modest (eyes most, head a little) and centred zero: {d}"
    assert d["jitterTarget"] == 0, f"a ±2 % detector jitter moved the target (the dead band is gone): {d}"
    assert d["gone"]["w"] < 0.01 and abs(d["gone"]["yaw"]) < 0.15, f"a lost person must hand the head back to idle: {d}"
    assert d["stay"]["yaw"] < -0.02, f"a farther face crossing behind stole the gaze: {d}"
    assert d["headRight"]["x"] > 0.05 and d["headRight"]["y"] > 0.01, f"AirPods: a turn to his right must turn the face right: {d}"
    assert 0 < d["seamX"] < 0.2, f"AirPods: a small turn across the sensor's ±π seam read as a whole turn: {d}"
    assert d["bridgeYaw"] == -0.3 and d["bridgePitch"] == 0.1, f"Core Motion's yaw (> 0 = left) must be flipped once: {d}"


def _disarmed(tmp_path: Path, file: str, old: str, new: str) -> dict:
    copy = tmp_path / "presence"
    shutil.copytree(PRESENCE, copy)
    src = (copy / file).read_text(encoding="utf-8")
    assert old in src, f"the disarm did not find its target in {file}: {old!r}"
    (copy / file).write_text(src.replace(old, new), encoding="utf-8")
    try:
        return _run(copy)
    finally:
        shutil.rmtree(copy, ignore_errors=True)


@node
def test_disarm_a_rig_without_look_at_keeps_its_head_still(tmp_path):
    assert not _follows(_disarmed(tmp_path, "rig.js", "    lookAt(r, dt);\n", "\n"))


@node
def test_disarm_an_unmirrored_frame_turns_the_face_the_wrong_way(tmp_path):
    assert not _follows(_disarmed(tmp_path, "look.js", "const X = (0.5 - d.x) * 2 * t * Z;", "const X = (d.x - 0.5) * 2 * t * Z;"))


@node
def test_disarm_a_face_that_draws_the_true_angle_swings_past_him(tmp_path):
    assert not _modest(_disarmed(tmp_path, "look.js", "x: clamp(yaw * k.flat, -k.maxX, k.maxX)", "x: yaw"))


@pytest.fixture
def desk():  # one page per test: a second Playwright cannot start while a module-wide one is open
    with open_phone(DESK, width=1280, height=800) as pg:
        pg.wait_for_timeout(600)
        yield pg


@pytest.fixture
def desk_off():  # the same desk on a device where he turned the camera off by hand
    with open_phone(DESK_OFF, width=1280, height=800) as pg:
        pg.wait_for_timeout(600)
        yield pg


def test_a_choice_by_hand_to_keep_it_off_is_kept_and_it_never_starts(desk_off):
    desk_off.wait_for_timeout(1500)
    s = desk_off.evaluate(STATE)
    assert desk_off.evaluate("() => window.__presence.presenceOn()"), "the face should be on for this check"
    assert s["gum"] == 0 and not s["live"] and not s["badge"], f"the camera started with its switch off: {s}"
    assert not s["checked"] and "ninguna imagen sale" in s["hint"], f"the switch stays off and says it stays here: {s}"


def test_on_by_default_it_starts_once_and_every_off_stops_it(desk):
    requests: list[tuple[str, str, str]] = []
    desk.on("request", lambda r: requests.append((r.url, r.method, r.post_data or "")))
    desk.wait_for_timeout(1200)                       # nothing stored: the first face asks for the camera by itself
    s = desk.evaluate(STATE)
    assert s["gum"] == 1 and s["live"] and s["badge"] and s["checked"], f"a fresh install did not start the camera with its badge: {s}"
    c = desk.evaluate("() => window.__gum[0]")
    assert c["audio"] is False and c["video"]["facingMode"] == "user", f"the camera asks for the front camera only: {c}"
    stats = desk.evaluate("() => window.__zaelarLook.stats()")
    assert stats["fps"] >= 8, f"the detector loop runs well under its rate: {stats}"

    # 4. nothing leaves: every request stays on the page's own host and none carries an image
    host = desk.url.split("/")[2]
    away = [u for u, _, _ in requests if u.split("/")[2] != host]
    assert not away, f"a request left the device while the camera ran: {away}"
    assert not [u for u, _, b in requests if "data:image" in b or len(b) > 4000], "a request carried an image"

    # the tab hidden → stopped; visible → started again
    desk.evaluate("() => { window.__hidden = true; document.dispatchEvent(new Event('visibilitychange')); }")
    desk.wait_for_timeout(300)
    s = desk.evaluate(STATE)
    assert s["stopped"] >= 1 and not s["live"] and not s["badge"], f"a hidden tab kept the camera: {s}"
    desk.evaluate("() => { window.__hidden = false; document.dispatchEvent(new Event('visibilitychange')); }")
    desk.wait_for_timeout(1000)
    assert desk.evaluate(STATE)["gum"] == 2, "the camera did not come back with the tab"

    # the face off → stopped (off means off); on → back
    n = desk.evaluate(STATE)["stopped"]
    desk.evaluate("() => window.__presence.setPresenceOn(false)")
    desk.wait_for_timeout(300)
    s = desk.evaluate(STATE)
    assert s["stopped"] > n and not s["live"], f"hiding the face kept the camera: {s}"
    desk.evaluate("() => window.__presence.setPresenceOn(true)")
    desk.wait_for_timeout(1000)
    assert desk.evaluate(STATE)["live"], "the face came back without its camera"

    # a black face (the engine asleep) covers everything, the badge too: the camera stops under it, and comes back
    n = desk.evaluate(STATE)["stopped"]
    desk.evaluate("() => window.__store.setDormant({ face: 'sleep', waking: false })")
    desk.wait_for_timeout(300)
    s = desk.evaluate(STATE)
    assert s["stopped"] > n and not s["live"] and not s["badge"], f"the camera ran unseen under the black veil: {s}"
    desk.evaluate("() => window.__store.setDormant({ face: '', waking: false })")
    desk.wait_for_timeout(1000)
    assert desk.evaluate(STATE)["live"], "the camera did not come back when the black veil lifted"

    # by voice: the screen that heard him runs the switch's own door (self-controls.js → look-state.js)
    n = desk.evaluate(STATE)["stopped"]
    desk.evaluate("async () => (await import('/frontend/app/services/self-controls.js?v=1')).applyControl({ act: 'camera_off' })")
    desk.wait_for_timeout(400)
    s = desk.evaluate(STATE)
    assert not s["on"] and not s["checked"] and s["stopped"] > n and not s["live"], f"«turn off the camera» kept it on: {s}"
    desk.evaluate("async () => (await import('/frontend/app/services/self-controls.js?v=1')).applyControl({ act: 'camera_on' })")
    desk.wait_for_timeout(1000)
    s = desk.evaluate(STATE)
    assert s["on"] and s["checked"] and s["live"], f"«look at me» did not turn the camera back on: {s}"

    # the badge is the way out: a tap turns the switch off, for this device
    n = desk.evaluate(STATE)["stopped"]
    desk.click(".hb-cam")
    desk.wait_for_timeout(300)
    s = desk.evaluate(STATE)
    assert not s["on"] and not s["checked"] and s["stopped"] > n and not s["badge"], f"the badge did not turn it off: {s}"
    assert json.loads(desk.evaluate("() => localStorage.getItem('hb_presence_look')")) == {"camera": False, "airpods": False}


def test_a_refused_camera_turns_the_switch_off_says_why_and_never_asks_again():
    with open_phone("window.__refuseFirst = true;" + DESK, width=1280, height=800) as pg:
        pg.wait_for_timeout(1200)                     # the first face asked, and the browser said no
        s = pg.evaluate(STATE)
        assert s["gum"] == 1 and not s["on"] and not s["checked"] and not s["live"], f"a refused camera left the switch on: {s}"
        assert "bloqueada" in s["hint"], f"the switch must say the camera is blocked: {s}"
        assert json.loads(pg.evaluate("() => localStorage.getItem('hb_presence_look')"))["camera"] is False, \
            "the refusal must be stored like a choice, or the next load asks again"
        # everything that would start a camera happens again: the tab, the face — nothing asks a second time
        pg.evaluate("() => { window.__hidden = true; document.dispatchEvent(new Event('visibilitychange')); }")
        pg.evaluate("() => { window.__hidden = false; document.dispatchEvent(new Event('visibilitychange')); }")
        pg.evaluate("() => { window.__presence.setPresenceOn(false); window.__presence.setPresenceOn(true); }")
        pg.wait_for_timeout(800)
        assert pg.evaluate("() => window.__gum.length") == 1, "a refused camera was asked for again (a prompt loop)"
        assert not pg._errors, pg._errors


def test_disarm_a_gate_forced_open_starts_the_camera_with_the_switch_off():
    served: list[str] = []

    def mutated(route):
        src = (PRESENCE / "LookAtMe.js").read_text(encoding="utf-8")
        assert "wants(lookCamera())" in src
        body = src.replace("const want = wants(lookCamera());", "const want = wants(true);")
        served.append(body)
        route.fulfill(status=200, content_type="text/javascript", body=body)

    with open_phone(DESK_OFF, width=1280, height=800, routes=[("**/presence/LookAtMe.js*", mutated)]) as pg:
        pg.wait_for_timeout(1500)
        assert served and "wants(true)" in served[0], "the disarm did not land"
        assert pg.evaluate("() => window.__gum.length") >= 1, "the gate forced open did not start the camera — the check is blind"


# ── the phone: the rows at the bottom of Settings, the AirPods only where the native app can read them ─────────────
PHONE = """
  const { MOBILE_SURFACES } = await import('/frontend/mobile/app/shell/mobile-surfaces.js?v=4');
  document.body.append(MOBILE_SURFACES.find(s => s.id === 'settings').comp());
  window.__store.setMobileSettingsOpen(true);
"""
# the iOS app's page glue (`mobile-app/www/in-app.js`): `window.ZaelarNative.headMotion`
NATIVE = """
  window.__hm = { started: 0, stopped: 0, emit: null };
  window.ZaelarNative = { headMotion: {
    available: async () => true,
    start: async (cb) => { window.__hm.started++; window.__hm.emit = cb; return true; },
    stop: async () => { window.__hm.stopped++; } } };
"""
ROWS = """() => { const rows = [...document.querySelectorAll('.zm-page[data-page="settings"] .zm-toggle')];
  const i = (s) => rows.findIndex(r => r.matches(s));
  return { n: rows.length, cam: i('.zm-look-cam'), air: i('.zm-look-airpods'),
           camText: (rows[i('.zm-look-cam')] || {}).innerText || '' }; }"""


def test_the_phone_has_the_camera_switch_at_the_bottom_and_no_airpods_on_the_web():
    with open_phone(FAKE_CAMERA + PHONE) as pg:
        pg.wait_for_timeout(800)
        r = pg.evaluate(ROWS)
        assert r["cam"] == r["n"] - 1, f"the camera switch is the last row of the phone's Settings: {r}"
        assert "Cámara: el agente te mira" in r["camText"], r
        assert r["air"] == -1, f"the AirPods switch shows on the plain web, where nothing can read them: {r}"
        assert pg.evaluate("() => window.__gum.length") == 0, "the phone's Settings started the camera"


def test_inside_the_native_app_the_airpods_switch_drives_the_plugin():
    with open_phone(FAKE_CAMERA_OFF + NATIVE + PHONE + """
      const { PresenceLayer } = await import('/frontend/app/presence/PresenceLayer.js?v=1');
      document.body.append(PresenceLayer());""") as pg:
        pg.wait_for_timeout(800)
        r = pg.evaluate(ROWS)
        assert r["air"] == r["n"] - 1 and r["cam"] == r["n"] - 2, f"the AirPods switch, under the camera's: {r}"
        pg.click(".zm-look-airpods")
        pg.wait_for_timeout(500)
        hm = pg.evaluate("() => ({ started: window.__hm.started, listening: !!window.__hm.emit })")
        assert hm == {"started": 1, "listening": True}, f"the switch did not start the headphone bridge: {hm}"
        pg.click(".zm-look-airpods")
        pg.wait_for_timeout(300)
        assert pg.evaluate("() => window.__hm.stopped") == 1, "turning the switch off did not stop the plugin"
        assert pg.evaluate("() => window.__gum.length") == 0, "the AirPods switch started the camera"
        assert not pg._errors, pg._errors


TOP_BAR = """
  const trw = document.createElement('div'); trw.className = 'trw';
  const tr = document.createElement('div'); tr.className = 'tr'; trw.append(tr);
  for (const id of ['statusBtn', 'memBtn', 'cfgBtn']) { const b = document.createElement('button'); b.id = id; tr.append(b); }
  document.body.append(trw);
"""


def test_on_the_desktop_the_camera_badge_sits_in_the_top_bar_right_after_the_status():
    # operator 2026-11-18: on the desktop the «● Camera» belongs to the user's side of the top bar, next to ◉;
    # with no visible bar (the phone shell) it keeps floating over the screen
    with open_phone(FAKE_CAMERA + TOP_BAR + MOUNT, width=1280, height=800) as desk:
        desk.wait_for_timeout(1200)
        where = desk.evaluate("""() => { const b = document.querySelector('.hb-cam');
          return b && { parent: b.parentElement.className, prev: b.previousElementSibling && b.previousElementSibling.id,
                        inBar: b.classList.contains('in-bar'), icon: !!b.querySelector('.hb-cam-ic svg'),
                        word: getComputedStyle(b.querySelector('span')).display }; }""")
    # in the bar it is an ICON (a camera like the bar's others, no red dot — operator 2026-11-24), never the word
    assert where == {"parent": "tr", "prev": "statusBtn", "inBar": True, "icon": True, "word": "none"}, \
        f"the camera badge is not a camera icon beside the status: {where}"


def test_in_the_top_bar_the_camera_stays_when_off_and_a_tap_turns_it_back_on():
    # operator 2026-11-22: he turned the camera off from the top bar and its icon VANISHED; like every switch of that
    # bar it stays, struck through, and the same tap turns it on again
    q = """() => { const b = document.querySelector('.hb-cam');
      return b && { inBar: b.classList.contains('in-bar'), off: b.classList.contains('is-off'),
                    dot: !!b.querySelector('i'), on: window.__look.lookCamera(),
                    struck: b.querySelector('.hb-cam-ic svg').querySelectorAll('path').length === 2 }; }"""
    with open_phone(FAKE_CAMERA + TOP_BAR + MOUNT, width=1280, height=800) as desk:
        desk.wait_for_timeout(1200)
        live = desk.evaluate(q)
        assert live == {"inBar": True, "off": False, "dot": False, "on": True, "struck": False}, live   # no red dot: it read as «recording» (2026-11-24)
        desk.click(".hb-cam")
        desk.wait_for_timeout(300)
        off = desk.evaluate(q)
        assert off == {"inBar": True, "off": True, "dot": False, "on": False, "struck": True}, \
            f"turned off, the camera left the bar instead of staying struck through: {off}"
        desk.click(".hb-cam")
        desk.wait_for_timeout(1200)
        again = desk.evaluate(q)
        assert again["on"] and not again["off"] and not again["dot"], f"a second tap did not turn it back on: {again}"
        assert not desk._errors, desk._errors
