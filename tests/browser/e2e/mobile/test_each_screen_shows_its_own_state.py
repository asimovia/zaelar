"""Each screen shows its OWN state, the same on the desktop bar and the phone dock (V2-792 §9, node 4.271).

Operator, 2026-10-25, dictating on the phone while the desktop showed the ⏻ of a stopped agent: on the desktop,
«voice on another screen» wore the same ⏻ face as «stopped», and pressing it to switch the agent on STOPPED the whole
agent, phone included (measured on his Machine: three `run stop` from the desktop in two minutes). His spec:

  off        → the ⏻ in grey;                        a tap switches the agent ON (server first)
  holder     → the orb, grey;                        a tap switches it OFF
  speaking   → the orb, ORANGE (only here);          a tap switches it OFF
  secondary  → the orb, grey, the slashed mic over it, never orange;   a tap BRINGS THE VOICE HERE
  icons      → grey off/closed, lilac on/open; the mic and the speaker lilac only while really live on THIS screen.

The PHONE since V2-956 T7 (2026-12-03) has no orb: its centre is the mic, its stop is the ⏻ that rises over the mic
after his mute, and «the agent talks here» is the voice bar on the dock's edge turning orange. The DESKTOP bar mirrors
it since 2026-12-10 (lib/bar-order.js): the mic at the centre, the ⏻ there while stopped, the stop of a running agent
the ⏻ in its ☰, and the same voice bar on its top edge.

Two real browsers (a 1280 desktop with the eye docked in the bar, a 390 phone) on one preview of the engine; every
state is set on the page's own store and READ from the rendered page — classes, computed colours, and which request a
tap sends. A source check cannot see a ⏻ face showing in the mic's place.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from two_screens import TwoScreens  # noqa: E402

STATES = {
    "off": "s.setPowerOff(true); s.setRemoteHeld(false); s.setStarted(false); s.setBotSpeaking(false);",
    "secondary": "s.setPowerOff(false); s.setStarted(false); s.setRemoteHeld(true); s.setBotSpeaking(true);",
    "holder": "s.setPowerOff(false); s.setRemoteHeld(false); s.setStarted(true); s.setBotSpeaking(false);",
    "speaking": "s.setPowerOff(false); s.setRemoteHeld(false); s.setStarted(true); s.setBotSpeaking(true);",
}

SET = """async (code) => { const s = await import('/static/app/core/store.js?v=2'); s.setBootReady(true);
  s.setMicMuted && s.setMicMuted(false); s.setBotMuted(false); s.setChatOpen(true);
  new Function('s', code)(s); await new Promise(r => setTimeout(r, 1300)); return s.screenState(); }"""

COLOURS = """(sel) => { const css = getComputedStyle(document.documentElement);
  const probe = (v) => { const e = document.createElement('i'); e.style.color = `var(${v})`; document.body.appendChild(e);
    const c = getComputedStyle(e).color; e.remove(); return c; };
  const lilac = probe('--hb-accent'), grey = probe('--hb-muted-2');
  const out = {}; for (const [k, q] of Object.entries(sel)) { const e = document.querySelector(q);
    const c = e ? getComputedStyle(e).color : null; out[k] = c === lilac ? 'lilac' : c === grey ? 'grey' : c; }
  return out; }"""

DESK_READ = """() => { const vis = (e) => !!e && getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none';
  const bar = document.querySelector('#wrail .zm-vbar i');
  const m = bar ? getComputedStyle(bar).backgroundColor.match(/\\d+/g) : null;
  return { pwrFace: vis(document.querySelector('#wrail .zm-pwr:not(.zm-hide)')), micShown: vis(document.querySelector('#wrail .zm-centre [data-ctl="mic"]:not(.zm-hide)')),
           pwrCtl: (document.querySelector('#wrail .zm-pwr:not(.zm-hide)') || {}).className || '',   // the ⏻ on screen
           barWarm: m && vis(document.querySelector('#wrail .zm-vbar')) ? (+m[0]) - (+m[2]) : null }; }"""

PHONE_READ = """() => { const vis = (e) => !!e && !e.classList.contains('zm-hide') && getComputedStyle(e).display !== 'none';
  const bar = document.querySelector('.zm-dock .zm-vbar i');
  const m = bar ? getComputedStyle(bar).backgroundColor.match(/\\d+/g) : null;
  return { pwrFace: vis(document.querySelector('.zm-pwr')), orbBtn: vis(document.querySelector('.zm-dock .zm-mic')),
           barShown: vis(document.querySelector('.zm-dock .zm-vbar')),
           barWarm: m && vis(document.querySelector('.zm-dock .zm-vbar')) ? (+m[0]) - (+m[2]) : null }; }"""

TAP = """async (sel) => { window.__sent = []; const f = window.fetch;
  window.fetch = (u, o) => { window.__sent.push(String(u)); return f(u, o); };
  document.querySelector(sel).click(); await new Promise(r => setTimeout(r, 700));
  window.fetch = f; return window.__sent.filter(u => /\\/api\\/(session\\/|run)/.test(u)); }"""


@pytest.fixture(scope="module")
def seen():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:  # pragma: no cover
        pytest.skip("playwright not installed")
    out = {"desk": {}, "phone": {}, "tap": {}}
    with TwoScreens(desk_init="localStorage.setItem('hb_orb_dock','bar');", spy=False, own_voice=True) as ts:
        for name, code in STATES.items():
            for side, pg, read in (("desk", ts.desk, DESK_READ), ("phone", ts.phone, PHONE_READ)):
                got = pg.evaluate(SET, code)
                r = pg.evaluate(read)
                r["screenState"] = got
                r["warm"] = r.get("barWarm")
                r["icons"] = pg.evaluate(COLOURS, {"mic": '[data-ctl="mic"]', "chat": '#wrail .wr-chat',
                                                   "spk": '[data-ctl="spk"]'} if side == "desk"
                                         else {"mic": '.zm-ic[data-ctl="mic"]'})
                out[side][name] = r
        # what a tap SENDS, per state: the centre (⏻ stopped, the mic elsewhere) and the stop of a running agent
        for name in ("secondary", "holder", "off"):
            ts.desk.evaluate(SET, STATES[name])
            if name == "secondary":   # a screen that gave the voice away closed its own mic (session-lk `_standDown`)
                ts.desk.evaluate("async () => (await import('/static/app/core/store.js?v=2')).setMicMuted(true)")
            if name == "holder":   # the ONE dock: the desktop stops as the phone does — his mute raises the ⏻ over the mic
                ts.desk.evaluate("""async () => { (await import('/static/app/core/store.js?v=2')).setMicWire(true);
                    document.querySelector('#wrail .zm-mic').click(); await new Promise(r => setTimeout(r, 300)); }""")
            out["tap"][("desk", name)] = ts.desk.evaluate(TAP, {"off": "#wrail .zm-pwr", "holder": "#wrail .zm-popoff.show",
                                                               "secondary": "#wrail .zm-mic"}[name])
            ts.phone.evaluate(SET, STATES[name])
            if name == "holder":   # the phone's stop: his mute raises the ⏻ over the mic (V2-956 T7)
                # The desktop's tap just stopped the ONE engine both screens share, and this screen heard it while SET
                # waited: the state is put back in the same breath as the mute, or there is no ⏻ to raise over an off dock.
                ts.phone.evaluate("""async (code) => { const s = await import('/static/app/core/store.js?v=2');
                    new Function('s', code)(s);
                    s.setMicWire(true);   // a live capture, as on a phone that holds the voice (no room in a preview)
                    document.querySelector('.zm-dock .zm-mic').click(); await new Promise(r => setTimeout(r, 300)); }""",
                                  STATES[name])
            if name == "secondary":   # a screen that gave the voice away closed its own mic (session-lk `_standDown`)
                ts.phone.evaluate("""async () => { const s = await import('/static/app/core/store.js?v=2');
                    s.setMicMuted(true); }""")
            out["tap"][("phone", name)] = ts.phone.evaluate(
                TAP, {"off": ".zm-pwr", "holder": ".zm-popoff.show", "secondary": ".zm-dock .zm-mic"}[name])
        out["errors"] = list(ts.errors)
    return out


@pytest.mark.parametrize("name", list(STATES))
def test_the_store_derives_the_screen_state(seen, name):
    assert seen["desk"][name]["screenState"] == name and seen["phone"][name]["screenState"] == name


def test_stopped_wears_the_grey_power_symbol_on_both(seen):
    d, p = seen["desk"]["off"], seen["phone"]["off"]
    assert d["pwrFace"] and not d["micShown"], d
    assert "off" in d["pwrCtl"].split(), d
    assert p["pwrFace"] and not p["orbBtn"], p


@pytest.mark.parametrize("name", ["secondary", "holder", "speaking"])
def test_a_running_agent_never_wears_the_power_symbol(seen, name):
    d, p = seen["desk"][name], seen["phone"][name]
    assert not d["pwrFace"] and d["micShown"], (name, d)
    assert not d["pwrCtl"], f"a running agent shows the mic, not a ⏻ (the eye's lid is not mounted in the bar): {d}"
    assert not p["pwrFace"] and p["orbBtn"], (name, p)


def test_the_secondary_screen_is_never_orange(seen):
    d, p = seen["desk"]["secondary"], seen["phone"]["secondary"]
    for side in (d, p):
        assert side["warm"] is None or side["warm"] < 30, f"the agent is speaking elsewhere; this orb stays grey: {side}"


def test_the_orb_is_orange_only_while_the_agent_talks_on_the_screen_that_holds_the_voice(seen):
    for side in ("phone", "desk"):   # the «orb» is the voice bar on the bar's edge (V2-956 T7; the desk 2026-12-10)
        hold, talk = seen[side]["holder"]["warm"], seen[side]["speaking"]["warm"]
        assert hold is not None and talk is not None, (side, hold, talk)
        assert talk > 40 and hold < 30, f"{side}: grey while quiet ({hold:.0f}), orange while talking ({talk:.0f})"


def test_icons_are_lilac_only_when_really_on_here(seen):
    d = seen["desk"]
    assert d["holder"]["icons"]["mic"] == "lilac" and d["holder"]["icons"]["spk"] == "lilac", d["holder"]["icons"]
    for st in ("secondary", "off"):
        assert d[st]["icons"]["mic"] == "grey" and d[st]["icons"]["spk"] == "grey", (st, d[st]["icons"])
        assert d[st]["icons"]["chat"] == "lilac", f"an OPEN chat is lilac whatever the agent does ({st})"
    p = seen["phone"]
    assert p["holder"]["icons"]["mic"] == "lilac" and p["secondary"]["icons"]["mic"] == "grey", p


def test_a_tap_on_the_secondary_centre_brings_the_voice_and_never_stops_anything(seen):
    for side in ("desk", "phone"):
        sent = seen["tap"][(side, "secondary")]
        assert any("/api/session/steal" in u for u in sent), (side, sent)
        assert not any("/api/run/stop" in u for u in sent), f"{side}: a tap on «voice elsewhere» stopped the agent"


def test_a_tap_on_the_holder_stops_and_on_the_stopped_starts_the_server_first(seen):
    for side in ("desk", "phone"):
        assert any("/api/run/stop" in u for u in seen["tap"][(side, "holder")]), side
        sent = seen["tap"][(side, "off")]
        # FIRST — before the session's own look at the server (GET /api/run) or its claim on the voice lock.
        assert sent and "/api/run/start" in sent[0], f"{side}: the server's switch goes FIRST: {sent}"


def test_no_page_error(seen):
    assert not seen["errors"], seen["errors"]
