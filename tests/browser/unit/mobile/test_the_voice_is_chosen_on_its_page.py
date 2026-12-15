"""The agent's voice is chosen on a page of its own: the ☰ voice row opens it, a tap marks a voice and «Use this voice»
saves it through the one writer (`POST /api/settings` `assistant_voice`), the ✓ moves to it and the bar says so.

Before: the ☰ row stepped to the next voice in place, with nothing on screen to say it had (2026-12-15). The picker is
ONE module (`app/components/VoicePicker.js`), mounted by the phone's page and by the desktop's ⚙ › Voice.

RENDERED: the real surfaces and stylesheets in Chromium at 393×852 with touch, in Spanish; `/api/voices` stubbed.
"""
from __future__ import annotations

import json

import pytest

from tests.browser.unit.mobile.phone_page import PACK, open_phone, shot

ES = PACK["es"]
_ROWS = [{"voice": "v-ana", "name": "Ana", "gender": "f", "where": "Español (España)"},
         {"voice": "v-leo", "name": "Leo", "gender": "m", "where": "Español (México)"},
         {"voice": "v-sol", "name": "Sol", "gender": "f", "where": "Español (España)"}] + [
         {"voice": f"v-x{i}", "name": f"Voz {i}", "gender": "m", "where": "Español"} for i in range(12)]
_VOICES = {"provider": "inworld", "provider_name": "Inworld", "language": "Español (España)", "voice": "v-x9",
           "current": 12, "rows": _ROWS,
           "voices": [r["name"] for r in _ROWS], "ids": [r["voice"] for r in _ROWS], "genders": [r["gender"] for r in _ROWS]}

SETUP = """
  const { MOBILE_SURFACES } = await import('/frontend/mobile/app/shell/mobile-surfaces.js?v=4');
  for (const s of MOBILE_SURFACES) if (['dock', 'menu', 'voice'].includes(s.id)) document.body.append(s.comp());
  (await import('/frontend/mobile/app/shell/pages.js?v=1')).onePageAtATime();
  window.__store.setMobileMenuOpen(true);
"""


def _json(body):
    return lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(body))


@pytest.fixture()
def phone():
    saved: list[dict] = []

    def settings(r):
        if r.request.method == "POST":
            saved.append(json.loads(r.request.post_data or "{}"))
        _json({"ok": True, "needs_reconnect": False})(r)
    with open_phone(SETUP, routes=[("**/api/voices", _json(_VOICES)), ("**/api/settings", settings)]) as pg:
        pg.wait_for_timeout(200)
        pg._saved = saved
        yield pg


def _open(pg):
    pg.tap(f".zm-page[data-page='menu'] .zm-row:has-text('{ES['mobile.voice']}')")
    pg.wait_for_selector(".zm-page[data-page='voice'].open .vp-row")


def test_the_menu_row_opens_the_voice_page_on_the_current_voice(phone):
    _open(phone)
    assert phone.evaluate("() => [...document.querySelectorAll('.zm-page.open')].map(e => e.dataset.page)") == ["voice"]
    now = phone.locator(".vp-row:has(.vp-now)")
    assert now.count() == 1 and now.get_attribute("data-voice") == "v-x9"
    assert now.get_attribute("aria-checked") == "true"
    assert phone.locator(".vp-use").is_disabled(), "nothing to use until another voice is marked"
    phone.wait_for_timeout(350)
    shot(phone, "voice-page")


def test_use_this_voice_saves_it_through_the_one_writer_and_says_so(phone):
    _open(phone)
    phone.tap(".vp-row[data-voice='v-leo']")
    assert not phone.locator(".vp-use").is_disabled()
    phone.tap(".vp-use")
    phone.wait_for_selector(".vp-said.done")
    assert phone._saved == [{"assistant_voice": "v-leo"}], phone._saved
    assert phone.locator(".vp-row:has(.vp-now)").get_attribute("data-voice") == "v-leo", "the ✓ moved to the saved voice"
    assert "Leo" in phone.locator(".vp-said").inner_text()
    assert phone.locator(".vp-use").is_disabled()
    shot(phone, "voice-saved")


def test_the_gender_filter_keeps_only_that_gender(phone):
    _open(phone)
    phone.tap(f".vp-sex .hb-tab:has-text('{ES['voice.picker.male']}')")
    shown = phone.evaluate("() => [...document.querySelectorAll('.vp-row')].map(r => r.dataset.voice)")
    assert shown and "v-ana" not in shown and "v-sol" not in shown and "v-leo" in shown, shown


def test_the_page_opens_on_the_current_voice_and_names_provider_and_language(phone):
    _open(phone)
    assert phone.locator(".vp-from b").inner_text() == "Inworld · Español (España)"
    g = phone.evaluate("""() => { const l = document.querySelector('.vp-list').getBoundingClientRect();
        const r = document.querySelector('.vp-row[data-voice="v-x9"]').getBoundingClientRect();
        return {top: l.top, bottom: l.bottom, rt: r.top, rb: r.bottom}; }""")
    assert g["rt"] >= g["top"] and g["rb"] <= g["bottom"], f"the current voice opens out of view: {g}"


def test_the_bar_is_the_foot_of_the_list_above_the_dock(phone):
    """Nothing scrolls under «Use this voice»: the list is its own scroller and ends where the bar begins."""
    _open(phone)
    phone.tap(".vp-row[data-voice='v-x0']")
    g = phone.evaluate("""() => { const q = s => document.querySelector(s).getBoundingClientRect();
        return {list: q('.vp-list').bottom, bar: q('.vp-bar').top, barB: q('.vp-bar').bottom, dock: q('.zm-dock').top,
                scrolls: document.querySelector('.vp-list').scrollHeight > document.querySelector('.vp-list').clientHeight}; }""")
    assert g["scrolls"], "the fixture's list no longer overflows"
    assert abs(g["list"] - g["bar"]) <= 1, f"rows show under the bar: {g}"
    assert g["barB"] <= g["dock"] + 1, f"«Use this voice» is under the dock: {g}"


def test_listen_plays_a_sample_of_the_marked_voice_and_says_when_capped():
    """▶ asks `/api/test-voice` for the MARKED voice and plays it on this device (play is stubbed: no sound in a
    test); a capped device (429) is told so instead of silence."""
    asked: list = []
    status = {"code": 200}

    def sample(r):
        asked.append(json.loads(r.request.post_data or "{}"))
        if status["code"] != 200:
            return r.fulfill(status=status["code"], content_type="application/json", body="{}")
        r.fulfill(status=200, content_type="audio/wav", body=b"RIFF0000WAVE")
    setup = SETUP + "\n  window.__played = []; HTMLMediaElement.prototype.play = function () { window.__played.push(this.src); return Promise.resolve(); };"
    with open_phone(setup, routes=[("**/api/voices", _json(_VOICES)), ("**/api/test-voice", sample)]) as pg:
        pg.wait_for_timeout(200)
        _open(pg)
        pg.tap(".vp-row[data-voice='v-leo']")
        pg.tap(".vp-play")
        pg.wait_for_timeout(300)
        assert asked and asked[0]["voice"] == "v-leo" and asked[0].get("dev"), asked
        assert pg.evaluate("() => window.__played.length") == 1, "the sample was not played"
        status["code"] = 429
        pg.tap(".vp-play")
        pg.wait_for_selector(".vp-said.cap")
        assert not pg._errors, pg._errors
