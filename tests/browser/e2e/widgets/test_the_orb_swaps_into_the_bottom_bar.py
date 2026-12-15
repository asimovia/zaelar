"""V2-623 → V2-928 → 2026-12-10 — the orb's controls live in the bottom bar, which mirrors the phone dock.

V2-928 (operator, 2026-11-17): the big eye is HIDDEN, never deleted; the bar's face button shows/hides the agent's face
(`#presence`), persisted across a reload. 2026-12-10 (operator): the bar mirrors the phone dock — the MIC at the centre
(it replaced the orb), the controls in the ONE order both shells read (lib/bar-order.js: ☰ · 💬 · 🤖 · «only my voice» | 🎤 | 🔊 · 📷 · ▦ —
2026-12-15: ONE dock, `components/Dock.js`, mounted by both shells), the rest in the one ☰ (lib/menu-def.js); the ⏻ takes the centre only while the agent is stopped; the agent's voice is a thin bar on the top
edge. The one canvas stays in the hidden eye (the 4.19 lesson: never re-created). Memory moved upstairs (V2-623).
Every case here measures the rendered app: where things are, whether they show, and what a real click moves.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time

import pytest

ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

PREVIEW = '''
import sys; sys.path.insert(0, %r)
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from server import pages, i18n_api
app = FastAPI(); app.include_router(pages.router); app.include_router(i18n_api.router)
app.mount("/static", StaticFiles(directory=%r), name="static")
uvicorn.run(app, host="127.0.0.1", port=%d, log_level="critical")
'''

_STATE = """() => {
  const orb = document.getElementById('orb');
  const wrap = document.getElementById('orbwrap');
  const pwr = document.querySelector('#wrail .zm-pwr');
  const swap = document.querySelector('.wr-pop [data-id="face"]');   // the ☰'s face row (lib/menu-def.js)
  const rail = document.querySelector('#wrail');
  const lid = [...document.querySelectorAll('.orbctl button')];
  const vis = el => { if (!el) return false; const r = el.getBoundingClientRect();
                      return r.width > 0 && r.height > 0 && getComputedStyle(el).display !== 'none'; };
  const ids = (sel) => [...document.querySelectorAll(sel)].filter(vis).map(b => b.dataset.bar);
  const rr = rail ? rail.getBoundingClientRect() : null;
  const mic = document.querySelector('#wrail .zm-centre [data-ctl="mic"]');
  return {
    barMode: document.body.classList.contains('hb-orb-bar'),
    orbParent: orb && orb.parentElement ? (orb.parentElement.classList[0] || orb.parentElement.tagName) : null,
    orbVisible: vis(orb),
    eyeChromeShown: vis(document.querySelector('#orbwrap .orbctl')),
    activityShown: !!wrap && getComputedStyle(document.getElementById('activity')).display !== 'none',
    left: ids('#wrail .zm-left [data-bar]'), right: ids('#wrail .zm-right [data-bar]'),
    micShown: vis(mic), micOff: mic ? Math.abs(mic.getBoundingClientRect().left + mic.getBoundingClientRect().width / 2 - innerWidth / 2) : null,
    pwrShown: vis(pwr), pwrTitle: pwr ? pwr.getAttribute('aria-label') || '' : '',
    vbar: !!document.querySelector('#wrail .zm-vbar'),
    swapInMenu: !!swap && !!swap.closest('.wr-pop'), swapTitle: swap ? swap.querySelector('span').textContent : '',
    rail: rr ? {top: Math.round(rr.top), bottom: Math.round(rr.bottom),
                left: Math.round(rr.left), w: Math.round(rr.width), h: Math.round(rr.height)} : null,
    lidTitles: lid.map(b => b.getAttribute('title') || ''),
    nine: new Set([...document.querySelectorAll('[data-ctl]')].map(b => b.dataset.ctl)
                  .filter(c => ['tobar', 'mic', 'spk', 'cam', 'pwr', 'cap', 'chat', 'bot', 'lock'].includes(c))).size,
    memOnLid: lid.some(b => ((b.getAttribute('title') || '').toLowerCase().includes('memor'))),
    memBtn: !!document.getElementById('memBtn'),
    face: !!document.querySelector('#presence canvas'),
    swapOn: !!swap && swap.getAttribute('aria-checked') === 'true',
    memBtnOn: !!(document.getElementById('memBtn') || {classList:{contains:()=>false}}).classList.contains('on'),
    // Stray TEXT nodes among the moved buttons. Element.append(null) does not throw — it prints the literal word
    // "null" (the 2026-09-09 operator screenshot: seven of them beside the orb), so any non-empty text directly
    // inside these containers is a rendering bug, never content.
    strayText: (() => {
      const scopes = [document.querySelector('#orbwrap .orbctl'), ...document.querySelectorAll('#wrail .zm-side, #wrail .zm-centre'),
                      ...document.querySelectorAll('.wr-pop .wr-prow')].filter(Boolean);
      let s = '';
      for (const sc of scopes) for (const n of sc.childNodes)
        if (n.nodeType === 3 && n.textContent.trim()) s += n.textContent.trim();
      return s;
    })(),
  };
}"""


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.fixture(scope="module")
def run():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:  # pragma: no cover
        pytest.skip("playwright not installed")
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-c", PREVIEW % (ENGINE, os.path.join(ENGINE, "frontend"), port)],
                            cwd=ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close(); break
        except OSError:
            time.sleep(0.5)
    else:  # pragma: no cover
        proc.terminate(); pytest.skip("preview server never came up")
    time.sleep(1.0)
    yield f"http://127.0.0.1:{port}/"
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:  # pragma: no cover
        proc.kill()


def _boot(pg, url):
    pg.goto(url, wait_until="domcontentloaded")
    pg.wait_for_timeout(2200)
    pg.evaluate("() => document.querySelectorAll('.boot-ovl, .lang-onb, .lang-onb-veil').forEach(e=>e.remove())")
    pg.wait_for_timeout(300)


@pytest.fixture(scope="module")
def measured(run):
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1280, "height": 800})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        _boot(pg, run)
        out["eye"] = out["bar"] = pg.evaluate(_STATE)      # the eye is retired: the boot IS bar mode, face on
        out["boot_and_swap_errors"] = list(errors)

        # The bar's swap hides the face (a REAL click on the rendered button)…
        pg.evaluate("() => document.querySelector('.wr-pop [data-id=face]').click()")
        pg.wait_for_timeout(400)
        out["face_off"] = pg.evaluate(_STATE)

        # …the choice survives a reload (the retry path: the bar's slot may mount after the orb)…
        _boot(pg, run)
        out["bar_reload"] = pg.evaluate(_STATE)

        # …and the same button brings the face back.
        pg.evaluate("() => document.querySelector('.wr-pop [data-id=face]').click()")
        pg.wait_for_timeout(400)
        out["back"] = pg.evaluate(_STATE)

        # The memory button now lives in the TopBar; clicking it must flip its own on-state (the same
        # store.memOpen the orb's old lid button drove). Done LAST: the map's own fetches are not this
        # preview server's problem and must not poison the swap flow's error ledger above.
        pg.evaluate("() => document.getElementById('memBtn').click()")
        pg.wait_for_timeout(300)
        out["mem_after_click"] = pg.evaluate(_STATE)

        # V2-792 §9: the ⏻ face means STOPPED and nothing else. Measured the way a stopped agent really arrives on a
        # screen — the switch persisted off and the orb in the bar, then a load (this preview has no run switch).
        # (The guard keeps this preview's first-run takeover — it has no language chosen — from wiping the page.)
        pg.evaluate("() => { sessionStorage.setItem('hb_first_run_takeover', '1'); }")
        pg.evaluate("async () => { (await import('/static/app/core/store.js?v=2')).setPowerOff(true); }")
        pg.wait_for_timeout(500)
        out["bar_off"] = pg.evaluate(_STATE)
        b.close()
    return out


def test_the_eye_is_retired_and_the_bar_boots_with_the_mic_at_the_centre(measured):
    """V2-928: the big eye is hidden (not deleted); 2026-12-10: the mic is the bar's centre, the canvas stays in the eye."""
    e = measured["eye"]
    assert e["barMode"] and e["micShown"] and e["micOff"] <= 1, f"the mic sits at the bar's true centre: {e}"
    assert e["orbParent"] == "orbcore" and not e["orbVisible"], f"the one canvas stays, hidden, in the eye: {e}"
    assert e["vbar"], "the agent's voice is the bar's top edge, as on the phone"
    assert not e["eyeChromeShown"], f"the eye chrome must stay hidden: {e}"
    assert e["swapInMenu"] and e["swapOn"] and e["face"], f"the face is on by default, its toggle in the ☰: {e}"
    assert e["swapTitle"] and "." not in e["swapTitle"].split(" ")[0], f"raw i18n key on the toggle: {e['swapTitle']!r}"
    assert measured["boot_and_swap_errors"] == [], measured["boot_and_swap_errors"]


def test_the_bar_owns_the_bottom_edge(measured):
    """«move the left bar to bottom» — full width, bottom edge, a shallow band."""
    r = measured["eye"]["rail"]
    assert r and r["left"] <= 1 and r["w"] >= 1280 * 0.95, r
    assert r["bottom"] >= 799 and r["h"] < 80, r


def test_the_face_button_hides_the_face(measured):
    b = measured["face_off"]
    assert not b["face"] and not b["swapOn"], f"the face must be gone, the toggle off: {b}"
    assert b["barMode"] and b["micShown"], f"hiding the face must not move the bar: {b}"


def test_the_bar_mirrors_the_phone_dock(measured):
    """2026-12-10/15 (operator): the phone's order around the mic — ☰ · 💬 · 🤖 · «only my voice» | 🎤 | 🔊 · 📷 · ▦, the
    wide dock showing the two switches a phone keeps in its ☰ (the 🔒 screen lock is the phone's alone); the ⏻ takes the centre exactly while the agent is STOPPED (V2-792 §9)."""
    b = measured["bar"]
    assert b["left"] == ["menu", "chat", "bot", "lock"] and b["right"] == ["spk", "cam", "apps"], f"the declared order: {b}"
    assert not b["pwrShown"], f"not stopped → the mic, never the ⏻ face: {b}"
    off = measured["bar_off"]
    assert off["pwrShown"] and not off["micShown"], f"stopped → the ⏻ in the mic's place: {off}"
    assert off["pwrTitle"] and "." not in off["pwrTitle"].split(" ")[0], f"raw i18n key on the switch: {off['pwrTitle']!r}"


def test_the_choice_survives_a_reload(measured):
    b = measured["bar_reload"]
    assert b["barMode"] and b["micShown"], b
    assert not b["face"] and not b["swapOn"], f"a hidden face stays hidden after a reload: {b}"


def test_the_face_button_brings_the_face_back(measured):
    k = measured["back"]
    assert k["face"] and k["swapOn"], f"the face must come back, the toggle lit: {k}"


def test_the_memory_control_moved_to_the_top_bar(measured):
    """«quita el icono de la memoria del orbe. ponlo arriba a la derecha» — and the nine lid controls all survive (the
    eye can come back whole: hidden, not deleted), wherever the bar seated them."""
    e = measured["eye"]
    assert e["memBtn"], "the TopBar must carry the memory button now"
    assert not e["memOnLid"], f"the lid must NOT carry a memory control any more: {e['lidTitles']}"
    assert e["nine"] == 9, f"the nine controls must all survive: {e}"
    assert measured["mem_after_click"]["memBtnOn"], "clicking the TopBar memory button must open the map"


def test_no_lid_move_ever_prints_the_word_null(measured):
    # 2026-09-09, operator screenshot: "nullnullnullnullnullnullnull" floating beside the orb. Element.append(null)
    # coerces each null to the TEXT "null" instead of throwing. Measured across all four states so neither direction
    # of the move can reintroduce it.
    for state in ("eye", "face_off", "bar_reload", "back"):
        stray = measured[state]["strayText"]
        assert stray == "", f"stray text printed among the moved buttons in state '{state}': {stray!r}"
