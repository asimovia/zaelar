"""A short turn that reads as another language is MARKED, never dropped (R4 in shadow, node 4.623).

Two seconds of an English programme on a Spanish account came out of the speech provider as «month.», the ear let it
in and the agent answered nothing. The ear's guard marks `off_language` on the `conv_ear voice_lock` event it already
emits for a turn of at most `SHORT_WORDS` words none of which is in the configured language's packs and one of which is
in another language's (`voice.voice_lock.off_language` over `i18n.packs.vocabulary`) — and the turn goes in: the packs'
vocabulary is a screen's, not a language model (loanwords, «habla español»), so a discard waits for a measured
language-ID signal. Pinned here, for every declared language:
  · his own short lines — the acknowledgements, stop words and set phrases of its own pack — are not marked;
  · another language's short lines with no word of his are marked;
  · a word no pack knows (a name) and a longer line are not; the first run marks nothing;
  · the guard lets the marked turn in and carries the mark on its event, whatever the «stick to my voice» switch says.
Disarms seen red: the mark left off the event; the mark turned back into a discard.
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


def test_the_guard_lets_the_turn_in_and_marks_it_whatever_the_switch(monkeypatch):
    from voice import observer
    seen = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, *a, extra=None, **k: seen.append((kind, label, extra)))
    monkeypatch.setenv("ZAELAR_LANGUAGE", "es")
    monkeypatch.setattr(mic_input, "blocks_turn", lambda text: False)
    monkeypatch.setattr(attention, "evaluate", lambda text, now=None: attention.Verdict(True, "active_window"))
    monkeypatch.setattr(attention, "note_directed", lambda now=None: None)
    guards._lines.clear()

    def mark():
        return [e["off_language"] for k, lab, e in seen if (k, lab) == ("conv_ear", "voice_lock")][-1]
    for on, enrolled in ((False, False), (True, True)):
        VL.set_state(on, enrolled)
        assert guards.judge("month.", now=1000.0, rose=999.0) is None, "a marked turn still goes in (shadow)"
        assert mark() is True
        assert guards.judge("Vale.", now=1001.0, rose=1000.5) is None and mark() is False
