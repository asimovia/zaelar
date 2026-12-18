"""His OWN speaker and ⏻, by voice — one door with the buttons, on the screen that heard him.

He often talks to the agent from across the room. When its speaker bothers him he wants «Johnny, mutea el altavoz»
(it keeps listening) and, when he is done, «Johnny, apágate» (the session ends, exactly as the ⏻ ends it). Neither
had a route: the 🔊 and the ⏻ were buttons and nothing else.

The class: a control of the agent's own body that only a hand could reach. The mechanism: ONE `controls` act
(`nucleo/acts/self_controls.py`) that the model's `agent_controls` call reaches, and that the screen which heard him obeys by running its own
button (`frontend/app/services/sse.js` → `session.toggleBotMute` / `power.setPower`). Pinned here: an unknown act
is refused by the door; the event is scoped to the screen that heard him (`origin_dev`), and that screen runs the
button's function. (The lanes that reach the door through a whole turn
are the conversation manager's, pinned in `tests/conversation/`.)
"""
from __future__ import annotations

import re
from pathlib import Path



ENGINE = Path(__file__).resolve().parents[4]
_HISTORY = [{"role": "user", "text": "hola"}, {"role": "assistant", "text": "Hola, aquí estoy."}]


def test_an_unknown_act_is_refused_by_the_door():
    from nucleo.acts import self_controls
    fired = []
    assert self_controls.apply("explode", lambda *a, **k: fired.append(a), src="flash") is False
    assert fired == []


# ── 4. the screen that heard him, and the button it runs ──────────────────────────────────────────────────
def test_the_act_is_scoped_to_the_screen_that_heard_him_and_runs_the_buttons_door():
    scope = (ENGINE / "frontend/app/services/event-scope.js").read_text(encoding="utf-8")
    assert 'controls: "*"' in scope, "a «controls» act must land only on the origin screen (origin_dev)"
    sse = (ENGINE / "frontend/app/services/sse.js").read_text(encoding="utf-8")
    assert 'd.kind === "controls"' in sse and "self-controls.js" in sse, "the stream must hand `controls` to its module"
    body = (ENGINE / "frontend/app/services/self-controls.js").read_text(encoding="utf-8")
    assert "setPower(true" in body, "«off» must run the ⏻'s own door (power.setPower), not a copy of it"
    assert "toggleBotMute" in body and "openSpeakerHere" in body, "the 🔊 must run the speaker button's own door"
    face = (ENGINE / "frontend/app/presence/state.js").read_text(encoding="utf-8")
    assert "p.setPresenceOn(" in body and "togglePresence = (by) => setPresenceOn(" in face, \
        "the face by voice must run the ☺ button's own door (presence/state.js setPresenceOn)"
    orb = (ENGINE / "frontend/app/components/Orb.js").read_text(encoding="utf-8")
    assert "session.openSpeakerHere" in orb and "session.toggleBotMute" in orb and "power.togglePower" in orb, \
        "the button doors this act reuses moved — follow them"


# ── the disarm ────────────────────────────────────────────────────────────────────────────────────────────
# ── his VOICE by voice (same door, same table): male · female · the catalog · the settings · the language ─────
def test_the_screen_picks_a_random_other_voice_of_the_gender_and_saves_it_like_the_dropdown():
    body = (ENGINE / "frontend/app/services/self-controls.js").read_text(encoding="utf-8")
    # aae479764 (one picker for both shells): ONE save path, `voice-choice.chooseVoice`, which the screen goes through
    assert "voice-choice.js" in body and re.search(r"\.chooseVoice\(\s*ids\[\s*pick\s*\]\s*\)", body), \
        "the picker's own persistence door"
    savers = sorted(str(p.relative_to(ENGINE)) for p in (ENGINE / "frontend").rglob("*.js")
                    if re.search(r"saveSettings\(\s*\{\s*assistant_voice\s*:", p.read_text(encoding="utf-8")))
    assert savers == ["frontend/app/services/voice-choice.js"], ("the agent's voice is saved in one place", savers)
    assert 'genders[i] === gender && i !== d.current' in body, "another voice, of that gender"
    assert "rnd()" in body, "random"
    assert 'controls.language_locked' in body and "setConfigInitialSection(\"voice\")" in body
    api = (ENGINE / "server/voice_api.py").read_text(encoding="utf-8")
    assert '"genders"' in api and '"ids"' in api
    from voice.engine.speech.voices import voices_for
    g = [v.get("gender") for v in voices_for("cartesia")]
    assert "m" in g and "f" in g, "the catalog carries both genders"


def test_the_language_refusal_is_a_string_in_both_languages_and_invents_no_reset():
    import json
    for lang in ("es", "en"):
        ui = json.loads((ENGINE / f"i18n/genesis/{lang}/ui.json").read_text(encoding="utf-8"))
        assert ui["controls.language_locked"] and ui["controls.voices"], lang
    body = (ENGINE / "frontend/app/services/self-controls.js").read_text(encoding="utf-8")
    seg = body[body.index('act === "language"'):body.index('} else return false;')]
    assert "reset" not in seg.lower() and "setLang" not in seg and "applyLang" not in seg


# ── a chooser opened is said as one, never «Done.» ─────────────────────────────────────────────────────────
# Desktop, 2026-11-14: «quiero una voz nativa de España» → `agent_controls voice_settings`, a silent model, and the
# turn's ack said «Hecho.» over a panel that only waits for HIM to pick. The act says its own sentence.
# Disarm: `self_controls.said` → "" → the ack is «Hecho.»/«Done.» again.
