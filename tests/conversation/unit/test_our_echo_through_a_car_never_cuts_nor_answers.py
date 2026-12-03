"""Our own voice through a phone mic and a car's speakers never cuts our line nor enters as his words (node 13.254,
V2-956 §2.12).

A real car session (built-in mic, Bluetooth A2DP output, echo cancellation declared off so only words cut): the agent
read a list and was cut after two words, twice, with nothing said by him. The provider's interims over our echo
misheard one word of it («tienes toda» for «tienes cuatro»), and with two or three words heard one wrong word made
them his. Once cut, the car still played the next word of the line and it came back alone: a single word was never
judged, so it entered as his turn and was answered. The words below are invented with the same shape.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from nucleo.conversation_host import guards
from voice import echo_text

LIST = "Tienes cuatro: llevar las botas al taller, recoger el paquete de correos y lo del banco, que vence hoy."
NOTE = "Enviado: se cortó mientras te leía las tareas, sin que tú dijeras nada, y lo apunto como ruido del coche."


def _cuts(heard_steps, line=LIST, monkeypatch=None):
    """Our line sounds; his voice rose 0.9 s in and lasted; the interims arrive one after another, as in the car."""
    from voice import mic_input
    from voice.engine.pipeline import ear_tap
    monkeypatch.setenv(mic_input.AEC_ENV, "0")                       # the car route: only words may cut
    tap = ear_tap.Tap("holder", lambda f: None)
    cuts = []
    tap.on_barge, tap.min_barge_ms = (lambda: cuts.append(1)), 500
    tap.said(line)
    tap.playback(True, now_ms=0)
    t = 900
    for heard in heard_steps:
        tap.heard = tuple(heard.split())
        for _ in range(10):
            tap.edges.frame(True, t)
            t += 30
    return bool(cuts)


def test_a_misheard_word_of_our_echo_never_cuts_our_line(monkeypatch):
    """The car: «tiene» → «tienes toda» → «tienes cuatro» → «tienes cual?», and «si que tú» over «sin que tú dijeras
    nada». The old rule cut on the second interim and on the three words."""
    assert not echo_text.contained("tienes toda", LIST)                                 # the old rule: his words
    assert not _cuts(["tiene", "tienes toda", "tienes cuatro,", "tienes cual?"], monkeypatch=monkeypatch)
    assert not _cuts(["si", "si que tú", "si que tú dijera"], line=NOTE, monkeypatch=monkeypatch)


def test_his_own_words_over_our_line_still_cut_it(monkeypatch):
    """The car, a few seconds later: he spoke over the list's first word — «He hecho una pregunta» is his, and cuts."""
    assert _cuts(["De", "He hecho", "He hecho una pregunta"], monkeypatch=monkeypatch)
    assert _cuts(["para ya", "para ya por favor"], monkeypatch=monkeypatch)


@pytest.fixture
def ear(monkeypatch):
    from voice import attention, mic_input
    monkeypatch.setattr(mic_input, "blocks_turn", lambda text: False)
    monkeypatch.setattr(attention, "evaluate",
                        lambda text, now=None: SimpleNamespace(directed=True, reason="active_window"))
    monkeypatch.setattr(attention, "note_ambient", lambda text, now=None: None)
    monkeypatch.setattr(attention, "note_directed", lambda now=None: None)
    guards._lines.clear()
    yield
    guards._lines.clear()


def test_the_word_a_cut_line_still_played_comes_back_as_our_echo(ear):
    """The list cut after «Tienes cuatro: llevar las», then «botas» alone, 0.4 s later. A word past what sounded here,
    within the next few, is the device still playing us; anything else alone stays his."""
    guards.said(LIST, at=100.0)
    guards.ended(at=101.5, heard="Tienes cuatro: llevar las")
    assert guards.judge("botas.", now=103.0, rose=101.9) == "echo"
    assert guards.judge("taller", now=103.0, rose=101.9) == "echo"                   # three words in: still buffered
    assert guards.judge("paquete", now=103.0, rose=101.9) is None                   # further on: he never heard it
    assert guards.judge("vale", now=103.0, rose=101.9) is None                      # not ours at all: his
    assert guards.judge("¿Botas?", now=103.0, rose=101.9) is None                   # a question back is his
    assert guards.judge("botas", now=104.0, rose=103.8) is None                     # past the echo window: his


def test_a_line_that_sounded_whole_lets_a_single_word_through(ear):
    """Nothing was cut, so nothing was still playing: one word alone stays his, as before (a word is in most lines)."""
    guards.said("Mañana llevo las botas al taller.", at=100.0)
    guards.ended(at=102.0, heard="Mañana llevo las botas al taller.")
    assert guards.judge("taller", now=103.0, rose=102.5) is None
