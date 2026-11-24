"""A short turn in another language than the account's is not his (R4, node 4.622).

Two seconds of an English programme on a Spanish account came out of the speech provider as «month.», the ear let it
in and the agent answered nothing. The door that drops turns that are not his (`voice.voice_lock.admit_now`, read by
the ear's guards) also drops a turn of at most `SHORT_WORDS` words none of which is in the account language's packs
and one of which is in another language's (`i18n.packs.vocabulary`): any language, no word list. Pinned here, for
every declared language:
  · his own short lines — the acknowledgements, stop words and set phrases of its own pack — pass;
  · another language's short lines with no word of his pass for nothing: dropped;
  · a word no pack knows (a name) and a longer line pass; the first run, still finding his language, drops nothing;
  · the guard names the discard `off_language`, whatever the «stick to my voice» switch says.
Disarm seen red: the off-language check removed from `admit_now`.
"""
from __future__ import annotations

import pytest

from i18n import langs, packs
from nucleo.conversation_host import guards
from voice import attention, mic_input, voice_lock as VL

LANGS = packs.PRESET

#: what the operator named: a short «yes» of the account's own language always passes
HIS = {"es": ("Sí.", "Vale.", "Ok.", "Para."), "en": ("Yes.", "Okay.", "Sure.", "Stop.")}


def _short_lines(code: str) -> set[str]:
    sp = langs.spec(code)
    lines = {*sp.acks, *sp.fillers_ack, *sp.stop_keyterms}
    for intent in (langs.smalltalk_book(code).get("intents") or {}).values():
        lines |= set(intent.get("cues") or ())
    return {s for s in lines if 0 < len(packs.WORD.findall(s.lower())) <= VL.SHORT_WORDS}


@pytest.fixture(autouse=True)
def _known_language(monkeypatch):
    monkeypatch.setattr(langs, "first_run_auto", lambda: False)
    VL.set_state(False, False)
    yield
    VL.set_state(False, False)


@pytest.mark.parametrize("code", LANGS)
def test_a_short_line_of_his_own_language_passes(code):
    lines = _short_lines(code) | set(HIS.get(code, ()))
    assert len(lines) >= 5, f"{code}: the pack carries too few short lines to judge by"
    dropped = sorted(s for s in lines if VL.off_language(s, code))
    assert not dropped, f"{code}: his own short lines dropped as another language: {dropped}"


@pytest.mark.parametrize("code", LANGS)
def test_a_short_line_of_another_language_is_dropped(code):
    own = packs.vocabulary(code)
    foreign = {s for other in LANGS if other != code for s in _short_lines(other)
               if not any(w in own for w in packs.WORD.findall(s.lower()))}
    assert len(foreign) >= 3, f"{code}: too few foreign short lines to measure"
    kept = sorted(s for s in foreign if not VL.off_language(s, code))
    assert not kept, f"{code}: another language's short lines let in: {kept}"


def test_the_tv_word_of_the_incident_is_dropped_on_a_spanish_account():
    assert VL.off_language("month.", "es")
    assert not VL.off_language("month.", "en")


@pytest.mark.parametrize("code", LANGS)
def test_a_name_or_a_longer_line_passes(code):
    assert not VL.off_language("Rowan.", code), "a word no pack knows (a name) is never another language"
    other = next(c for c in LANGS if c != code)
    long_line = " ".join(sorted(packs.vocabulary(other) - packs.vocabulary(code))[:VL.SHORT_WORDS + 1])
    assert not VL.off_language(long_line, code), "a longer line is the provider's to judge"


def test_the_first_run_drops_nothing(monkeypatch):
    monkeypatch.setattr(langs, "first_run_auto", lambda: True)
    assert not VL.off_language("month.")


def test_the_guard_names_the_discard_whatever_the_switch(monkeypatch):
    monkeypatch.setenv("ZAELAR_LANGUAGE", "es")
    monkeypatch.setattr(mic_input, "blocks_turn", lambda text: False)
    monkeypatch.setattr(attention, "evaluate", lambda text, now=None: attention.Verdict(True, "active_window"))
    monkeypatch.setattr(attention, "note_directed", lambda now=None: None)
    guards._lines.clear()
    for on, enrolled in ((False, False), (True, True)):
        VL.set_state(on, enrolled)
        assert guards.judge("month.", now=1000.0, rose=999.0) == "off_language"
        assert guards.judge("Vale.", now=1001.0, rose=1000.5) is None
