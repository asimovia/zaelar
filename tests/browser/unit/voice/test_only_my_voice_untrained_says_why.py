"""«Only my voice» with no voice learned says WHY and leads to where it is trained (V2-651, node 4.704).

The orb's 🔒 with nothing enrolled filtered nothing and turning it on only lit a grey switch: nothing visible happened.
Now its press, and the voice (`controls` act `voice_id`, the same door: `voice-lock.explainVoiceLock`), raise the
tooltip's reason as an alert — «your voice is not trained» — whose button opens Settings ▸ Voice recognition. A trained
voice keeps the switch as it was. Rendered on the real desktop orb and alert, ES and EN.
"""
from __future__ import annotations

import pytest

from nucleo.acts import self_controls
from tests.browser.unit.mobile.phone_page import PACK, open_phone

DESK = """
  localStorage.removeItem('zaelar_spk_profile'); localStorage.setItem('hb_voice_lock', '0');   // off: turning it ON explains
  const { Orb } = await import('/frontend/app/components/Orb.js?v=3');
  const { Alert } = await import('/frontend/app/components/Alert.js?v=2');
  document.body.append(Orb()); document.body.append(Alert());
  window.__controls = await import('/frontend/app/services/self-controls.js?v=1');
"""

_SEEN = """() => { const a = document.querySelector('#alert');
  return { shown: a.classList.contains('show'), info: a.classList.contains('info'),
           title: (a.querySelector('.alert-title') || {}).textContent || '', msg: (a.querySelector('.alert-msg') || {}).textContent || '',
           act: (a.querySelector('.alert-act') || {}).textContent || '',
           open: window.__store.configOpen(), section: window.__store.configInitialSection() }; }"""


def test_the_act_is_one_of_the_agents_own_controls():
    assert "voice_id" in self_controls.ACTS
    for lang in ("es", "en"):
        for k in ("orb.voice_lock_untrained", "orb.voice_lock_untrained_why", "orb.voice_lock_train"):
            assert str(PACK[lang].get(k) or "").strip(), (lang, k)


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("how", ["click", "voice"])
def test_untrained_it_says_why_and_its_button_opens_voice_recognition(lang, how):
    ui = PACK[lang]
    with open_phone(DESK, lang=lang, width=1280, height=800) as pg:
        pg.wait_for_timeout(400)
        if how == "click":
            pg.click("[data-ctl='lock']")
        else:
            pg.evaluate("() => window.__controls.applyControl({ act: 'voice_id' })")
        pg.wait_for_timeout(250)
        s = pg.evaluate(_SEEN)
        assert s["shown"] and s["info"], s
        assert s["title"] == ui["orb.voice_lock_untrained"] and s["msg"] == ui["orb.voice_lock_untrained_why"], s
        assert s["act"] == ui["orb.voice_lock_train"] and not s["open"], s
        pg.click(".alert-act")
        pg.wait_for_timeout(250)
        s = pg.evaluate(_SEEN)
        assert not s["shown"] and s["open"] and s["section"] == "voiceid", s
        assert not pg._errors, pg._errors


def test_its_close_only_closes():
    with open_phone(DESK, width=1280, height=800) as pg:
        pg.wait_for_timeout(400)
        pg.click("[data-ctl='lock']")
        pg.wait_for_timeout(200)
        pg.click(".alert-x")
        pg.wait_for_timeout(200)
        s = pg.evaluate(_SEEN)
        assert not s["shown"] and not s["open"], s


def test_switching_it_off_always_works_even_untrained():
    """On with no voice learned, the 🔒 switches it OFF as always: the alert is only for turning it on."""
    with open_phone(DESK.replace("localStorage.setItem('hb_voice_lock', '0')", "localStorage.removeItem('hb_voice_lock')"),
                    width=1280, height=800) as pg:
        pg.wait_for_timeout(400)
        vl = "() => import('/frontend/app/services/voice-lock.js?v=1').then(v => v.voiceLock())"
        assert pg.evaluate(vl) is True
        pg.click("[data-ctl='lock']")
        pg.wait_for_timeout(200)
        assert pg.evaluate(vl) is False and not pg.evaluate(_SEEN)["shown"]


def test_a_trained_voice_keeps_the_switch():
    with open_phone(DESK, width=1280, height=800) as pg:
        pg.wait_for_timeout(400)
        pg.evaluate("""async () => { const v = await import('/frontend/app/services/voice-lock.js?v=1');
                       v.saveProfile({ v: 1, emb: [0.1, 0.2], learned_at: 1 }); window.__vl = v; }""")
        assert pg.evaluate("() => window.__vl.voiceEnrolled()")
        before = pg.evaluate("() => window.__vl.voiceLock()")
        pg.click("[data-ctl='lock']")
        pg.wait_for_timeout(200)
        s = pg.evaluate(_SEEN)
        assert not s["shown"] and pg.evaluate("() => window.__vl.voiceLock()") is (not before), s
