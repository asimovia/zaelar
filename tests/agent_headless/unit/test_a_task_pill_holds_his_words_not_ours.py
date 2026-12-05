"""What the core writes into his memory is his words and its data, never a sentence of ours (INI-083).

The memory is in his language. A fixed frame written by the core («El encargo … terminó el …») puts one language's
sentence in every pill, whatever language he speaks. A pill holds his words, the result and its data (an id, a day);
what it IS comes from its kind, which every reader prints or groups by. Measured on the closed commission
(`circuit.ledger.remembered`), in Spanish and in English: every word of the pill comes from what he asked or what was
delivered.
"""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest


def _words(s: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[^\W\d_]+", s or "")}


@pytest.mark.parametrize("title, goal, outcome", [
    ("Pisos en Gràcia", "búscame pisos de dos habitaciones en Gràcia por menos de 1.400", "Encontré 5 pisos; el mejor, 1.350 €."),
    ("Flights to Porto", "find me a cheap flight to Porto next Friday", "Three flights; the cheapest is 48 euros."),
    ("Regalo de Pau", "", "Una bici de segunda mano en Wallapop."),
])
def test_the_pill_of_a_closed_commission_holds_only_his_words_and_the_result(monkeypatch, title, goal, outcome):
    from memory import api as _memory
    from nucleo.circuit import ledger
    wrote = []
    monkeypatch.setattr(_memory, "write", lambda line, **k: wrote.append((line, k)))
    monkeypatch.setattr(_memory, "task_trace_ids", lambda uid: [])
    rec = SimpleNamespace(uid="row-77", title=title, goal=goal, verdict="met", kind="search")
    ledger.remembered(rec, state="done", outcome=outcome)
    (line, kw), = wrote
    assert line.startswith("[task:row-77] ") and kw["kind"] == "result"
    body = line.removeprefix("[task:row-77] ")
    assert re.match(r"\d{4}-\d{2}-\d{2} · ", body), "the day it ended is data the pill carries"
    ours = _words(body) - _words(f"{title} {goal} {outcome}")
    assert not ours, f"words the core wrote into his memory: {sorted(ours)}"
    assert outcome in line, "the whole result is kept"
