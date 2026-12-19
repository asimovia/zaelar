"""Settings › Voice › Voice recognition, RENDERED (V2-651 F1; simplified by the operator 2026-11-22).

The page is drawn with the ONE Settings layout from the real `settings/voice-id.js`, beside the real orb bar, over the
real `voice-lock.js` store. Pinned:
  · the page holds exactly ONE switch («Only my voice | Everyone») and ONE button, and no Cancel/Save bar;
  · the switch is a MIRROR of the bar's, both ways, applied at once;
  · the button opens a WIZARD in place of the page: the sentences, then one step per sentence (with a level meter),
    then «Save your new voice» / «Cancel and start again» — the new voice is kept ONLY on Save, cancelling keeps the
    old one (and the session's fingerprint gets it back), a failed training keeps it too;
  · deleting the voice is asked first («Do you want to delete your voice records?»);
  · the session owns the trainer and parks the tap toward the voice process while it trains (the agent pauses).
Disarms: the mirror effect removed, and a Save that keeps nothing — each served in place of the real module.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.browser.unit.mobile.phone_page import PACK, open_phone

ROOT = Path(__file__).resolve().parents[4]
ES = PACK["es"]
# voices as the speaker embedding keeps them (`lib/speaker-id.js` buildProfile): unit vectors of its model
OLD = {"kind": "campplus-voxceleb-int8", "vec": [1, 0], "n": 4, "rms": {"m": 0.1}, "learned_at": 1000}
NEW = {"kind": "campplus-voxceleb-int8", "vec": [0, 1], "n": 4, "rms": {"m": 0.2}}

SETUP = """
  localStorage.setItem('hb_voice_lock', '0');
  localStorage.setItem('zaelar_spk_profile', '%s');
  const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/frontend/app/styles.css'; document.head.append(l);
  window.__lock = await import('/frontend/app/services/voice-lock.js?v=1');
  const { Orb } = await import('/frontend/app/components/Orb.js?v=3');
  document.body.append(Orb());
  const vid = await import('/frontend/app/components/settings/voice-id.js?v=1');
  const host = document.createElement('div'); host.id = 'host'; document.body.append(host);
  host.innerHTML = vid.sec_voiceid();
  vid.wireVoiceId(host.querySelector('.set-page'));
  // the session's trainer, stood in: it reports progress, waits for __finish, and records a restore
  window.__restored = 0;
  window.__lock.useTrainer(({ onProgress, bindCancel }) => new Promise((res) => {
    onProgress(0, 0);                       // getting ready: no sentence is asked yet
    window.__progress = onProgress;
    window.__finish = (r) => res(r && r.ok ? { ...r, restore: () => { window.__restored++; } } : r);
    bindCancel(() => res({ ok: false, why: 'stopped' }));
  }));
""" % json.dumps(OLD)

_PAGE = """() => { const p = document.querySelector('[data-settings-page="voiceid"]');
  const q = (s) => p.querySelector(s), txt = (s) => (q(s) || {}).textContent || null;
  const vis = (el) => !!el && getComputedStyle(el).display !== 'none' && el.getClientRects().length > 0;
  return { crumb: [...q('.set-crumb').children].map(c => c.textContent).filter(x => x !== '›'),
           title: q('.set-title').textContent,
           seg: [...p.querySelectorAll('.set-seg-opt')].map(b => [b.textContent, b.getAttribute('aria-checked')]),
           buttons: [...p.querySelectorAll('.set-body button:not(.set-seg-opt)')].map(b => b.textContent),
           checkboxes: p.querySelectorAll('input[type=checkbox]').length, bar: vis(q('.set-actions')),
           state: txt('#cf_vid_state'), step: (q('.cf-vid-wiz') || {dataset: {}}).dataset.step || null,
           card: (q('#cf_vid_card') || {className: ''}).className, cardTitle: txt('.cf-vid-txt b'),
           prompt: txt('.cf-vid-prompt'), phrase: q('.cf-vid-phrase') && !q('.cf-vid-phrase').hidden ? txt('.cf-vid-phrase') : null,
           meter: !!q('.cf-vid-meter') && !!q('.cf-vid-mic'), dots: p.querySelectorAll('.cf-vid-dots i.is-done').length,
           heading: txt('.cf-vid-h'), list: [...p.querySelectorAll('.cf-vid-list li')].map(li => li.textContent),
           notice: txt('.cf-vid-notice'), status: txt('#cf_vid_status'), lock: window.__lock.voiceLock(), stored: localStorage.getItem('hb_voice_lock'),
           orb: document.querySelector('#orbwrap [data-ctl="lock"]').className, restored: window.__restored,
           profile: JSON.parse(localStorage.getItem('zaelar_spk_profile') || 'null') }; }"""


def _served(rel: str, old: str, new: str) -> tuple:
    src = (ROOT / rel).read_text(encoding="utf-8")
    assert old in src, f"the disarm of {rel} did not land"
    bad = src.replace(old, new)
    return (lambda url: url.split("?")[0].endswith("/" + rel)), \
        (lambda r: r.fulfill(status=200, content_type="text/javascript", body=bad))


def _click(tab, sel: str) -> dict:
    tab.click(f'[data-settings-page="voiceid"] {sel}')
    tab.wait_for_timeout(120)
    return tab.evaluate(_PAGE)


def _mirror(tab) -> tuple[dict, dict]:
    tab.click('#orbwrap [data-ctl="lock"]')
    tab.wait_for_timeout(100)
    after_bar = tab.evaluate(_PAGE)
    return after_bar, _click(tab, '.set-seg-opt[data-lock="0"]')   # «Everyone», on the page


def _train_to_the_end(tab) -> dict:
    _click(tab, ".cf-vid-train")
    _click(tab, ".cf-vid-start")
    tab.evaluate("() => window.__progress(0, 4)")
    tab.evaluate("() => window.__finish({ ok: true, profile: %s })" % json.dumps(NEW))
    tab.wait_for_timeout(150)
    return tab.evaluate(_PAGE)


def test_the_page_is_one_switch_and_one_button():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        p = tab.evaluate(_PAGE)
        assert p["crumb"] == [ES["config.tab.settings"], ES["config.sec.voice"], ES["config.sec.voiceid"]], p["crumb"]
        assert p["title"] == ES["config.voiceid.title"], p
        assert p["seg"] == [[ES["config.voiceid.lock_mine"], "false"], [ES["config.voiceid.lock_all"], "true"]], p["seg"]
        assert p["buttons"] == [ES["config.voiceid.train_again"], ES["config.voiceid.forget_btn"]], \
            f"a trained voice: «Train again» and the quiet delete, nothing else: {p['buttons']}"
        assert p["checkboxes"] == 0 and not p["bar"], "no checkbox and no Cancel/Save bar"
        assert "is-on" in p["card"] and p["cardTitle"] == ES["config.voiceid.state_on"], p
        assert p["state"].startswith(ES["config.voiceid.state_learned"].split("{when}")[0]), p["state"]
        assert not tab._errors, tab._errors


def test_the_switch_mirrors_the_bar_both_ways():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        bar, page = _mirror(tab)
        assert bar["status"] == ES["orb.voice_lock_uncalibrated"], bar
        assert bar["lock"] and bar["seg"][0][1] == "true", f"a click on the bar moves the switch: {bar}"
        assert not page["lock"] and page["stored"] == "0" and " off" in page["orb"], f"the page moves the bar: {page}"
        assert not tab._errors, tab._errors


def test_the_wizard_asks_each_sentence_and_keeps_the_voice_only_on_save():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        intro = _click(tab, ".cf-vid-train")
        assert intro["step"] == "intro" and intro["heading"] == ES["config.voiceid.intro"], intro
        assert intro["list"] == [ES[f"config.voiceid.phrase_{i}"] for i in (1, 2, 3, 4)], intro["list"]
        wait = _click(tab, ".cf-vid-start")
        assert wait["step"] == "steps" and wait["meter"], "the live microphone is drawn from the first second"
        assert wait["prompt"] == ES["config.voiceid.wait"] and wait["phrase"] is None, f"no sentence before ready: {wait}"
        tab.evaluate("() => window.__progress(0, 4)")
        tab.wait_for_timeout(80)
        one = tab.evaluate(_PAGE)
        assert one["prompt"] == ES["config.voiceid.say_now"], one["prompt"]
        assert one["phrase"] == "«" + ES["config.voiceid.phrase_1"] + "»", one["phrase"]
        tab.evaluate("() => window.__progress(1, 4)")
        tab.wait_for_timeout(80)
        two = tab.evaluate(_PAGE)
        assert two["phrase"] == "«" + ES["config.voiceid.phrase_2"] + "»" and two["dots"] == 1, "a learned sentence moves to step 2"
        tab.evaluate("() => window.__finish({ ok: true, profile: %s })" % json.dumps(NEW))
        tab.wait_for_timeout(150)
        done = tab.evaluate(_PAGE)
        assert done["step"] == "done" and done["heading"] == ES["config.voiceid.done"], done
        assert done["buttons"] == [ES["config.voiceid.save"], ES["config.voiceid.restart"]], done["buttons"]
        assert done["profile"]["vec"] == [1, 0], "nothing is kept before Save"
        saved = _click(tab, ".cf-vid-save")
        assert saved["step"] is None and saved["profile"]["vec"] == [0, 1], f"Save keeps the new voice: {saved}"
        assert saved["profile"]["learned_at"] > OLD["learned_at"], "and when it was learned"
        assert tab.evaluate("() => window.__lock.voiceEnrolled()") is True
        assert not tab._errors, tab._errors


def test_cancel_and_start_again_keeps_the_old_voice():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        _train_to_the_end(tab)
        p = _click(tab, ".cf-vid-restart")
        assert p["step"] == "intro" and p["profile"]["vec"] == [1, 0], p
        assert p["restored"] == 1, "the session's fingerprint gets the old voice back"
        assert tab.evaluate("() => window.__lock.voiceEnrolled()") is True
        assert not tab._errors, tab._errors


def test_a_failed_or_stopped_training_keeps_the_old_voice():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        _click(tab, ".cf-vid-train")
        _click(tab, ".cf-vid-start")
        tab.evaluate("() => window.__finish({ ok: false, why: 'timeout' })")
        tab.wait_for_timeout(150)
        bad = tab.evaluate(_PAGE)
        assert bad["step"] == "intro" and bad["notice"] == ES["config.voiceid.train_fail_timeout"], bad
        _click(tab, ".cf-vid-start")
        stopped = _click(tab, ".cf-vid-stop")   # stopped while it still got ready
        assert stopped["step"] is None and stopped["profile"]["vec"] == [1, 0], stopped
        assert not tab._errors, tab._errors


def test_the_disarm_a_mirror_removed_is_red():
    route = _served("frontend/app/components/settings/voice-id.js",
                    'b.setAttribute("aria-checked", String((b.dataset.lock === "1") === v))', "void v")
    with open_phone(SETUP, width=1280, height=800, routes=[route]) as tab:
        tab.wait_for_timeout(300)
        bar, _ = _mirror(tab)
        assert bar["seg"][0][1] == "false", "without the mirror the bar's click never reaches the switch — the check sees it"


def test_the_disarm_a_save_that_keeps_nothing_is_red():
    route = _served("frontend/app/services/voice-lock.js", "saveProfile({ ...p.profile", "void ({ ...p.profile")
    with open_phone(SETUP, width=1280, height=800, routes=[route]) as tab:
        tab.wait_for_timeout(300)
        _train_to_the_end(tab)
        p = _click(tab, ".cf-vid-save")
        assert p["profile"]["vec"] == [1, 0], "with the save disarmed the old voice stays — the check sees it"


def test_the_panel_lists_and_wires_the_page_and_the_session_pauses_the_agent():
    src = (ROOT / "frontend/app/components/ConfigPanel.js").read_text(encoding="utf-8")
    i, j = src.index('{ id: "voice", icon'), src.index('{ id: "voiceid", icon')
    assert 0 < j - i < 80, "Voice recognition sits right after Voice"
    assert "voiceid: () => S.sec_voiceid()" in src and 'activeSec === "voiceid") wireVoiceId(pg' in src
    s = (ROOT / "frontend/app/services/session-lk.js").read_text(encoding="utf-8")
    assert "vlock.useTrainer(" in s and '_endTrain({ ok: false, why: "stopped" })' in s, "the session owns the trainer"
    assert 'parked: _tapParked || !!_train' in s, "while it trains the tap is parked: nothing reaches the brain"


# ── «only the operator» (2026-11-21): on by default, and deleting his voice is asked first ───────────────────────────
def test_a_screen_that_never_touched_the_switch_has_it_ON():
    fresh = SETUP.replace("localStorage.setItem('hb_voice_lock', '0');", "localStorage.removeItem('hb_voice_lock');")
    with open_phone(fresh, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        p = tab.evaluate(_PAGE)
        assert p["lock"] and p["seg"][0][1] == "true" and p["stored"] is None, f"no record is ON: {p}"
        assert not tab._errors, tab._errors


def test_deleting_his_voice_is_asked_and_forgets_it():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        tab.evaluate("() => { window.__forgot = 0; window.__lock.useForget(() => { window.__forgot++; }); }")
        ask = _click(tab, ".cf-vid-forget")
        assert ask["step"] == "confirm" and ask["heading"] == ES["config.voiceid.forget_ask"], ask
        p = _click(tab, ".cf-vid-forget-yes")
        assert not p["lock"] and p["stored"] == "0" and p["status"] == ES["orb.voice_lock_unenrolled"]
        assert p["profile"] is None and tab.evaluate("() => window.__lock.voiceEnrolled()") is False, p
        assert tab.evaluate("() => window.__forgot") == 1, "the session's fingerprint forgets it too"
        assert p["step"] is None and p["state"] == ES["config.voiceid.state_none"], p
        assert p["buttons"] == [ES["config.voiceid.train_btn"]] and "is-on" not in p["card"], f"no voice: «Train my voice» only: {p}"
        assert not tab._errors, tab._errors


def test_with_his_microphone_off_the_first_step_turns_it_on():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.wait_for_timeout(300)
        tab.evaluate("async () => { const m = await import('/frontend/app/services/mic.js?v=1'); window.__mic = m; m.setMuted(true, 'test'); }")
        p = _click(tab, ".cf-vid-train")
        assert p["step"] == "mic" and p["heading"] == ES["config.voiceid.mic_needed"], p
        p = _click(tab, ".cf-vid-mic-on")
        assert p["step"] == "intro" and tab.evaluate("() => window.__mic.muted()") is False, f"the mic is on, on to the sentences: {p}"
        tab.evaluate("() => window.__mic.setMuted(false, 'test')")
        assert _click(tab, ".cf-vid-back")["step"] is None
        assert not tab._errors, tab._errors

def test_the_first_switch_press_requires_guided_setup_and_keeps_the_microphone_closed():
    fresh = SETUP.replace(json.dumps(OLD), "null")
    with open_phone(fresh, width=1280, height=800) as tab:
        tab.evaluate("() => window.__store.setMicMuted(true)")
        p = _click(tab, '.set-seg-opt[data-lock="1"]')
        assert p["step"] == "mic" and tab.evaluate("() => window.__store.micMuted()"), p
        assert p["stored"] == "0" and not p["lock"] and not p["profile"]
        tab.evaluate("""async () => {
          window.Capacitor = {isNativePlatform: () => true};
          window.__consent = await import('/frontend/app/services/ai-consent.js?v=1');
        }""")
        assert _click(tab, ".cf-vid-mic-on")["step"] == "mic"
        assert tab.evaluate("() => window.__consent.sheetOpen() && window.__store.micMuted()")
        assert _click(tab, ".cf-vid-back")["step"] is None
        assert not tab._errors, tab._errors


def test_solo_reconnect_cannot_enroll_the_next_voice_after_forgetting():
    with open_phone(SETUP.replace(json.dumps(OLD), "null"), width=1280, height=800) as tab:
        tab.evaluate("""async () => {
            history.replaceState(null, '', '?spk_calib=alone');
            const { SpeakerID } = await import('/frontend/app/lib/speaker-id.js?v=2');
            window.__session = async () => {
                const speaker = new SpeakerID(() => null, () => 16000, {
                    minEnroll: 2, embed: async () => new Float32Array([0, 1]),
                    isEnrollable: () => __lock.enrollAllowed(),
                    onState: s => { if (s.enrolled) __lock.saveProfile(speaker.profiles.operator); },
                });
                for (let i = 0; i < 2; i++) await speaker._judge(new Float32Array(16000), 16000);
                return speaker.enrolled();
            };
        }""")
        assert tab.evaluate("() => __session()"), "a labelled solo session can still learn"
        tab.evaluate("() => __lock.forgetVoice()")
        assert not tab.evaluate("() => __session()"), "reconnecting is not permission to learn again"
        assert not tab.evaluate("() => __lock.loadProfile()")
        _click(tab, ".cf-vid-train")
        _click(tab, ".cf-vid-start")
        assert tab.evaluate("() => __lock.enrollAllowed() && !__lock.enrollAllowed('tv') && !__lock.enrollAllowed('both')")
        tab.evaluate("() => __finish({ ok: true, profile: %s })" % json.dumps(NEW))
        assert not tab.evaluate("() => __lock.loadProfile()")
        assert _click(tab, ".cf-vid-save")["profile"]["vec"] == NEW["vec"]
        assert not tab._errors, tab._errors


def test_another_tab_forgets_the_session_and_switch_without_changing_preference():
    with open_phone(SETUP, width=1280, height=800) as tab:
        tab.evaluate("""() => {
            __lock.setVoiceLock(true);
            window.__forgot = 0;
            __lock.useForget(() => window.__forgot++);
            __lock.useTransport((topic, state) => { window.__last = state; });
        }""")
        assert tab.evaluate("() => __lock.voiceLock()")
        other = tab.context.new_page()
        other.route("**/api/**", lambda route: route.fulfill(json={}))
        other.goto(tab.url)
        other.evaluate("async () => (await import('/frontend/app/services/voice-lock.js?v=1')).forgetVoice()")
        tab.wait_for_function("() => !__lock.voiceEnrolled()", timeout=2000)
        assert tab.evaluate("() => [__forgot, __lock.voiceLearnedAt(), __last]") == [
            1, 0, {"on": False, "enrolled": False}]
        p = tab.evaluate(_PAGE)
        assert not p["lock"] and p["stored"] == "1" and p["status"] == ES["orb.voice_lock_unenrolled"]
        assert "is-on" not in p["card"] and p["buttons"] == [ES["config.voiceid.train_btn"]]
        assert not tab._errors, tab._errors
