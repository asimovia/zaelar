"""Approval belongs to one unchanged presentation: a whole declared label, the open generation, his words after it.
No model reads his answer (INI-103-T14): the readings and the judge these tests once covered are gone."""
import pytest

from nucleo.circuit import asked_last
from nucleo.request import consent_ask
from tests.agent_headless.unit.turn.test_current_answer_scope import _say, clock  # noqa: F401 — clock is a fixture


@pytest.mark.parametrize("text,options,expected", [
    ("Sí.", ["Sí", "No"], "yes"), ("Si", ["Sí", "No"], None),
    ("Yes?", ["Yes", "No"], None), ("“Yes”", ["Yes", "No"], None),
    ("No", ["No", "No"], None), ("Yes", ["Yes"], None),
    ("Yes", ["Yes", "No", "Later"], None), ("はい。", ["はい", "いいえ"], "yes"),
    ("Si\u0301", ["Sí", "No"], "yes"), ("Yes...", ["Yes", "No"], None)])
def test_only_a_unique_whole_label_is_literal(text, options, expected):
    assert consent_ask.declared_answer(text, options) == expected


@pytest.mark.parametrize("case", ["duplicate", "changed", "pending"])
def test_screen_pick_checks_the_open_generation(monkeypatch, case):
    from nucleo.cli import worker_api_asks as asks
    monkeypatch.setattr(asks, "open_asks", lambda **kw: [dict(task_id="row", ask_id="q", gen="one")])
    entry = dict(ask_id="q", gen="two" if case == "changed" else "one", state="pending",
                 options=["A", "A" if case == "duplicate" else "B"])
    monkeypatch.setattr(asks, "_artefact", lambda uid: entry)
    assert asks.screen_pick("row", "q", "A") == ((entry, 0) if case == "pending" else None)


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_voice_checks_overlap_before_skipping_a_statement(clock, offset):
    _say(clock, "question", endpoint="left")
    clock.t += 1
    _say(clock, "", endpoint="left")
    seen = asked_last.bound(origin=(round((clock.t + offset) * 1000), "left"), questions=True)
    assert (seen or {}).get("ask_id") == ("question" if offset >= 0 else None)
