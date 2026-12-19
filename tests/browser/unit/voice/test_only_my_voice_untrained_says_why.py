"""Without a voice the desktop opens recognition settings without touching the microphone."""
from __future__ import annotations

import pytest

from nucleo.acts import self_controls
from tests.browser.unit.mobile.phone_page import PACK, open_phone

DESK = """
  localStorage.removeItem('zaelar_spk_profile'); localStorage.setItem('hb_voice_lock', '0');
  const { Orb } = await import('/frontend/app/components/Orb.js?v=3');
  const { Alert } = await import('/frontend/app/components/Alert.js?v=2');
  document.body.append(Orb()); document.body.append(Alert());
  window.__controls = await import('/frontend/app/services/self-controls.js?v=1');
"""

_SEEN = """() => ({shown: document.querySelector('#alert').classList.contains('show'),
                     open: window.__store.configOpen(), section: window.__store.configInitialSection()})"""


def test_the_act_is_one_of_the_agents_own_controls():
    assert "voice_id" in self_controls.ACTS
    for lang in ("es", "en"):
        for k in ("orb.voice_lock_unenrolled", "orb.voice_lock_uncalibrated"):
            assert str(PACK[lang].get(k) or "").strip(), (lang, k)


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("how", ["click", "voice"])
def test_untrained_it_opens_voice_recognition_directly(lang, how):
    with open_phone(DESK, lang=lang, width=1280, height=800) as pg:
        pg.evaluate("() => window.__store.setMicMuted(true)")
        if how == "click":
            pg.click("[data-ctl='lock']")
        else:
            pg.evaluate("() => window.__controls.applyControl({ act: 'voice_id' })")
        pg.wait_for_timeout(250)
        s = pg.evaluate(_SEEN)
        assert not s["shown"] and s["open"] and s["section"] == "voiceid", s
        assert pg.evaluate("() => window.__store.micMuted() && localStorage.getItem('hb_voice_lock') === '0'")
        assert not pg._errors, pg._errors


def test_a_missing_profile_does_not_overwrite_the_default():
    with open_phone(DESK.replace("localStorage.setItem('hb_voice_lock', '0')", "localStorage.removeItem('hb_voice_lock')"),
                    width=1280, height=800) as pg:
        pg.click("[data-ctl='lock']")
        pg.wait_for_timeout(200)
        assert pg.evaluate(_SEEN)["open"]
        assert pg.evaluate("() => localStorage.getItem('hb_voice_lock')") is None


def test_a_trained_voice_keeps_the_switch():
    with open_phone(DESK, width=1280, height=800) as pg:
        pg.wait_for_timeout(400)
        pg.evaluate("""async () => { const v = await import('/frontend/app/services/voice-lock.js?v=1');
                       v.saveProfile({ kind: 'campplus-voxceleb-int8', vec: [0.1, 0.2], learned_at: 1 }); window.__vl = v; }""")
        assert pg.evaluate("() => window.__vl.voiceEnrolled()")
        before = pg.evaluate("() => window.__vl.voiceLock()")
        pg.click("[data-ctl='lock']")
        pg.wait_for_timeout(200)
        s = pg.evaluate(_SEEN)
        assert pg.locator("[data-ctl=lock]").get_attribute("aria-label") == PACK["es"]["orb.voice_lock_uncalibrated"]
        assert not s["shown"] and pg.evaluate("() => window.__vl.voiceLock()") is (not before), s
