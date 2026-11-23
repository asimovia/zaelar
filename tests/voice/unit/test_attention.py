#
# test_attention.py — attention gate (V2-015 · T134/T135/T136; content V2-??? 2026-08-16).
#
import asyncio

import pytest

from voice import attention


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("ZAELAR_ATTENTION", "ZAELAR_ATTENTION_WINDOW", "ZAELAR_WAKEWORDS"):
        monkeypatch.delenv(k, raising=False)
    attention.reset()
    attention.set_assistant_name("Zaelar")      # the gate is read with an agent named «Zaelar» (only a NAME wakes it)
    yield
    attention.reset()
    attention.set_assistant_name("")


# ── mode ────────────────────────────────────────────────────────────────────────────────────────────────
def test_mode_default_is_always():
    # Robot OFF by default = always listens and responds; the UI toggle switches to wake-word mode.
    assert attention.mode() == "always"


def test_mode_env_override(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "WakeWord")
    assert attention.mode() == "wakeword"


def test_mode_invalid_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "bogus")
    assert attention.mode() == "always"


# ── wake-word ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("txt", [
    "zaelar qué hora es", "Oye Zaelar, abre la agenda", "ZAELAR",
    "oye zaelar ayúdame",
])
def test_wakeword_detected(txt):
    assert attention.has_wakeword(txt)


@pytest.mark.parametrize("txt", [
    "qué hora es", "sí sí sí", "abro mi agenda", "pásame la sal por favor",
    "harvey pon música", "oye jarbi ayúdame",  # mishearings of the old name "harbee" — no longer wakewords
])
def test_wakeword_absent(txt):
    assert not attention.has_wakeword(txt)


def test_custom_wakewords(monkeypatch):
    monkeypatch.setenv("ZAELAR_WAKEWORDS", "colmena, abeja")
    assert attention.has_wakeword("oye colmena")
    assert not attention.has_wakeword("zaelar")   # The custom value REPLACES the default.


# ── evaluate: smart ─────────────────────────────────────────────────────────────────────────────────────
def test_smart_wakeword_is_directed(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    v = attention.evaluate("zaelar, cierra la agenda")
    assert v.directed and v.reason == "wakeword"


def test_smart_no_wakeword_no_window_is_ambient(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    v = attention.evaluate("sí claro, lo que tú digas")
    assert not v.directed and v.reason == "ambient"


def test_smart_active_window_is_directed(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    now = 1000.0
    attention.note_directed(now=now)
    v = attention.evaluate("y mañana qué tengo", now=now + 4)   # within the 5s ceiling (2026-09-10)
    assert v.directed and v.reason == "active_window"


def test_smart_window_expires(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    now = 1000.0
    attention.note_directed(now=now)
    v = attention.evaluate("y mañana qué tengo", now=now + 45)   # beyond 30s
    assert not v.directed and v.reason == "ambient"


def test_window_configurable_only_SHORTENS_in_smart_mode(monkeypatch):
    """The knob is an escape hatch that can shorten, never lengthen past the 5s ceiling (operator rule
    2026-09-10) — an old stored 60s must not silently defeat it."""
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    monkeypatch.setenv("ZAELAR_ATTENTION_WINDOW", "60")
    now = 1000.0
    attention.note_directed(now=now)
    assert not attention.evaluate("sigo hablando", now=now + 50).directed   # 60 clamps to 5
    monkeypatch.setenv("ZAELAR_ATTENTION_WINDOW", "3")
    attention.note_directed(now=now)
    assert not attention.evaluate("sigo hablando", now=now + 4).directed    # 3 genuinely shortens


# ── evaluate: wakeword / always / ptt ───────────────────────────────────────────────────────────────────
def test_wakeword_mode_ignores_window(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "wakeword")
    now = 1000.0
    attention.note_directed(now=now)
    assert not attention.evaluate("sin llamarle", now=now + 5).directed   # The window does NOT count.
    assert attention.evaluate("zaelar ayuda", now=now + 5).directed


def test_always_mode_everything_directed(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "always")
    assert attention.evaluate("cualquier cosa ambiente").directed


# ── evaluate_content: `always` mode JUDGES content (2026-08-16) ─────────────────────────────────────────
# Real live session: background noise ("Mira donde tú quieras, pero dame el ya...") ran a COMPLETE turn
# —including a real 3.3s web_search— before being discarded as ambient. `evaluate()` (above) still treats
# EVERYTHING as directed in `always`; `evaluate_content()` is what actually discriminates, and it is the only
# one used by the real voice turn (nucleo.py). The judge is injectable (`set_directed_judge`) so tests do not
# hit the network.
def _run(coro):
    return asyncio.run(coro)


def test_ptt_mode(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "ptt")
    assert not attention.evaluate("hola").directed
    attention.set_ptt(True)
    assert attention.evaluate("hola").directed
    attention.set_ptt(False)
    assert not attention.evaluate("hola").directed


# ── the window measures REAL silence, and only a directed turn can open it (2026-09-09, session 49e13093) ──
# Measured live in wake-word mode: the 30s window re-fed itself off every turn IT admitted, so the operator's
# conversation with a third person kept it alive indefinitely — «A ver, Raquel, ¿a qué hora comemos?» came in
# as `active_window` 13.9s after zaelar's last word, and zaelar answered a family conversation for a minute.

def _smart(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")


def test_the_window_is_per_mode_5s_in_wake_word_30s_in_always(monkeypatch):
    assert attention.window_s() == 30.0     # always: V2-531's no-judge dialogue continuity keeps its 30s
    _smart(monkeypatch)
    # Wake word: hard 5s ceiling (operator, 2026-09-10: «ninguna pausa puede pasar de 5 segundos» — he
    # measured 12s pauses keeping the mic attentive and ruled them out; supersedes 2026-09-09's 12s).
    assert attention.window_s() == 5.0


def test_third_party_talk_after_the_bot_finished_is_ambient(monkeypatch):
    _smart(monkeypatch)
    t = 1000.0
    attention.note_directed(now=t)                      # «No.»
    attention.note_bot_speech(True, now=t + 1)
    attention.note_bot_speech(False, now=t + 6)         # «Perfecto, Ricard. Aquí estoy…» ends
    v = attention.evaluate("A ver, Raquel, ¿a qué hora comemos?", now=t + 20)   # 14s of real silence
    assert not v.directed and v.reason == "ambient"


def test_an_answer_after_a_reply_longer_than_the_window_is_still_directed(monkeypatch):
    # The window is anchored to zaelar's LAST WORD, not the operator's last turn: a 20s reply must not leave
    # the operator's «Vale.» five seconds later marked ambient.
    _smart(monkeypatch)
    t = 1000.0
    attention.note_directed(now=t)
    attention.note_bot_speech(True, now=t + 1)
    attention.note_bot_speech(False, now=t + 21)        # reply outlives the 12s window
    assert attention.evaluate("Vale.", now=t + 26).directed


def test_a_barge_in_while_the_bot_still_talks_is_directed(monkeypatch):
    _smart(monkeypatch)
    t = 1000.0
    attention.note_directed(now=t)
    attention.note_bot_speech(True, now=t + 1)          # still talking at t+15, window would have expired
    assert attention.evaluate("espera, mejor otro", now=t + 15).directed


def test_the_KICKOFF_never_OPENS_a_window(monkeypatch):
    # Zaelar speaking on its OWN INITIATIVE grants no hands-free attention: the documented decision at the
    # gate call site is about the greeting — a session starting mid-meeting must not open with a free window
    # into which ambient speech can walk. RE-SCOPED 2026-09-10 (V2-655): it used to be written as «the bot's
    # own speech NEVER opens a window», which is not what that decision says and is what left the operator
    # unheard for sixteen turns after a delivery the agent owed him. An utterance ARMED by
    # `note_addressed_speech()` does open one — see test_if_it_talks_to_you_it_listens_to_you.py. Unarmed
    # speech, which is what the kickoff is, still only HOLDS a window a directed turn already opened.
    _smart(monkeypatch)
    t = 1000.0
    attention.note_bot_speech(True, now=t)
    attention.note_bot_speech(False, now=t + 5)
    v = attention.evaluate("qué frío hace hoy", now=t + 6)
    assert not v.directed and v.reason == "ambient"


def test_reset_clears_the_bot_hold(monkeypatch):
    _smart(monkeypatch)
    attention.note_directed(now=1000.0)
    attention.note_bot_speech(True, now=1001.0)
    attention.reset()
    assert not attention.evaluate("sigo hablando", now=1002.0).directed


# ── the window is DYNAMIC per reply: 4-15s by what the exchange looks like (2026-09-09) ────────────────────
# Operator directive: after «dime el tiempo» → «Hecho.» four seconds of open mic is plenty; mid-errand or
# right after zaelar ASKS something, fifteen is the natural pause. Deterministic, model-free
# (voice/attention_window.py); the reply that just finished sizes the window it re-anchors.
from voice import attention_window


def test_a_bare_ack_to_a_one_shot_order_earns_the_short_window():
    assert attention_window.hint("Hecho.", dialogue_turns=1, task_live=False) == 5.0


def test_NO_shape_may_exceed_the_5s_ceiling():
    """Operator rule 2026-09-10: «ninguna pausa puede ser tan grande si estamos hablando con el sistema —
    a los 5 segundos se apaga». The scale still distinguishes the shapes underneath, but every rung clamps
    to 5s — including the two that used to earn 15s (a reply that asks, a live errand) and the 12s dialogue
    window he measured live and ruled out."""
    asks = attention_window.hint("¿Quieres que te ponga alguno de la lista?", dialogue_turns=1, task_live=False)
    live = attention_window.hint("Hecho.", dialogue_turns=1, task_live=True)
    dialogue = attention_window.hint("Pues de garajes caseros te recomendaría un par de canales.",
                                     dialogue_turns=4, task_live=False)
    base = attention_window.hint("Te lo apunto para el viernes por la tarde.", dialogue_turns=1, task_live=False)
    assert asks == live == dialogue == base == 5.0
    assert attention_window.MAX_S == 5.0


def test_note_reply_drives_window_s_in_smart_mode_and_the_ceiling_beats_the_override(monkeypatch):
    _smart(monkeypatch)
    monkeypatch.setattr(attention_window, "live_task", lambda: False)
    t = 1000.0
    attention.note_directed(now=t)
    attention.note_reply("Hecho.", now=t + 2)
    assert attention.window_s() == 5.0
    attention.note_reply("¿Te lo pongo?", now=t + 4)
    assert attention.window_s() == 5.0      # even a question caps at the ceiling (2026-09-10)
    # The env override can SHORTEN…
    monkeypatch.setenv("ZAELAR_ATTENTION_WINDOW", "3")
    assert attention.window_s() == 3.0
    # …but never lengthen past the ceiling: the ⚙ knob used to offer 15-120s, and an old stored value must
    # not silently defeat the rule.
    monkeypatch.setenv("ZAELAR_ATTENTION_WINDOW", "20")
    assert attention.window_s() == 5.0


# ── instant wake-word spotting + reclaiming the speech said BEFORE the name (2026-09-09) ───────────────────
# Operator: the orb lit 1-3s after the wake word (STT-final + the whole turn gate in between), and «Ostras,
# para la música, Johnny» lost its order — the fragments before the name were judged ambient and dropped, so
# the model only ever saw «Johnny».

def test_a_wakeword_turn_reclaims_the_ambient_speech_just_before_it(monkeypatch):
    _smart(monkeypatch)
    t = 1000.0
    attention.note_ambient("Ostras, para la música,", now=t)
    assert attention.reclaim_ambient_tail("Johnny.", now=t + 3) == "Ostras, para la música, Johnny."


def test_the_tail_is_consumed_and_never_feeds_two_turns(monkeypatch):
    _smart(monkeypatch)
    t = 1000.0
    attention.note_ambient("para la música,", now=t)
    attention.reclaim_ambient_tail("Johnny.", now=t + 2)
    assert attention.reclaim_ambient_tail("Johnny, ¿me oyes?", now=t + 5) == "Johnny, ¿me oyes?"


def test_old_ambient_speech_is_not_reclaimed(monkeypatch):
    # Nobody ends a half-minute-old sentence with the wake word — stale room chatter must not ride in.
    _smart(monkeypatch)
    attention.note_ambient("esto es charla de hace rato", now=1000.0)
    assert attention.reclaim_ambient_tail("Johnny, hola", now=1020.0) == "Johnny, hola"


def test_wakeword_spotting_emits_once_per_burst(monkeypatch):
    hits = []
    import voice.observer as _obs
    monkeypatch.setattr(_obs, "emit", lambda *a, **k: hits.append(a))
    attention.note_wakeword_spotted(now=1000.0)
    attention.note_wakeword_spotted(now=1001.0)   # interims repeat within the same utterance → deduped
    attention.note_wakeword_spotted(now=1005.0)   # a later burst may light again
    assert len(hits) == 2


# ── V2-646: a TYPED turn is never ambient ────────────────────────────────────────────────────────────────
# Measured live 2026-09-09 22:30:39: the operator TYPED «puedes ponermela en youtube o de alguna forma?»,
# the model spent its 51 tokens on a `play_video` the canvas-license guard vetoed as context-bleed, the
# `deduped` flag marked the turn handled, and the mute backstop stayed quiet — completion_chars=0 and no
# answer at all to a question he had sat down and written. The V2-633/634 silence exemptions exist for
# AMBIENT speech dragged in from the room; a typed sentence can never be that, and this is the fact the
# provider reads to tell the two apart.

def test_a_typed_turn_is_stamped_and_readable():
    attention.note_typed(now=1000.0)
    assert attention.was_typed(now=1000.5), "the turn being handled right after a typed message IS typed"


def test_the_typed_stamp_expires_so_a_later_spoken_turn_is_not_mislabelled():
    attention.note_typed(now=1000.0)
    assert not attention.was_typed(now=1000.0 + 46.0), \
        "a chat message from minutes ago must never re-classify a spoken turn as typed"


def test_with_nothing_typed_the_answer_is_no():
    attention._state["typed_at"] = 0.0
    assert not attention.was_typed(now=1000.0)


# ── a mode flip closes the standing window NOW (operator, 2026-09-10) ─────────────────────────────────────
# He activated the wake-word mode and the orb stayed orange 20+ seconds, riding out a window opened under
# the previous mode: «en el momento en que se activa el modo, en 3 segundos quiero el orbe gris».

def test_a_mode_flip_closes_an_open_window(monkeypatch):
    _smart(monkeypatch)
    t = 1000.0
    attention.note_directed(now=t)
    assert attention.window_open(now=t + 1)
    attention.on_mode_change("smart")
    assert not attention.window_open(now=t + 1)


def test_the_flip_tells_the_clients_so_the_ring_darkens_at_once(monkeypatch):
    import voice.observer as observer
    seen = []
    monkeypatch.setattr(observer, "emit", lambda *a, **k: seen.append((a, k)))
    attention.on_mode_change("smart")
    assert any(a[:2] == ("ui", "orb:attention") for a, _ in seen)


def test_settings_update_is_the_seam_and_only_a_REAL_change_wipes_the_window(monkeypatch, tmp_path):
    """Every mode writer (⚙ panel, the 🤖 button, the voice directive) goes through config.settings.update.
    A bulk save re-sending the SAME mode must not wipe a live conversation window."""
    from config import settings as cfg
    monkeypatch.setattr(cfg, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setenv("ZAELAR_ATTENTION", "always")    # register the key so teardown restores it (V2-571)
    cfg.update({"attention_mode": "smart"})             # change → wipes
    t = 2000.0
    attention.note_directed(now=t)
    assert attention.window_open(now=t + 1)
    cfg.update({"attention_mode": "smart"})             # SAME value → must not wipe
    assert attention.window_open(now=t + 1)
    cfg.update({"attention_mode": "always"})            # real change → wipes
    assert attention._state["last_directed"] == 0.0


# ── V2-704 · WITHOUT A DIALOGUE FRAME THERE IS NO VERDICT ─────────────────────────────────────────────────
# Measured live, session 08d9f6eb of 2026-09-15. The operator reconnected to a session idle for 1 014 s, so the
# window was cold and the brain had not spoken yet: `context` was "". He said «Contact», then «Contact to the
# kryptonite». Both came back `llm_ambient` and were dropped, and he spent three minutes talking to a wall.
#
# The judge's ONE measured strength is the frame: `_DIRECTED_SYSTEM`'s own note records that presenting the
# assistant's last utterance as «Zaelar acaba de decir …» is what flips «¿me estás escuchando?» from ambient to
# directed, 3/3, and that without it a second-person sentence reads as two people in a room. With no context
# the model is shown a bare line of audio — that is not the judgement this gate was built on, so it may not
# discard anything. The exposure is bounded and already priced by this module's own rule («ante la duda, marca
# DIRIGIDO»): it ends the moment the assistant speaks once.


# ── and the observability says WHICH of the two things happened ───────────────────────────────────────────
def test_warm_is_a_different_question_from_open():
    """In `always` mode `window_open()` is permanently true — the microphone IS the window — so a discarded
    turn was logged with `window_open: true` beside it and the log contradicted itself. `window_warm()` answers
    the thing an incident needs: was anybody judging this turn at all."""
    now = 1000.0
    attention.note_directed(now=now)
    assert attention.window_warm(now=now + 5) is True
    assert attention.window_warm(now=now + attention.window_s() + 1) is False

