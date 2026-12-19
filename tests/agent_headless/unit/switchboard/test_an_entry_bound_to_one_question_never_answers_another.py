"""An entry of his BOUND to one question never answers another (V2-979 step 7, PR A: the binding as an added veto).

`asked_last.bound(iv)` names the question presented to his entry, or abstains. The answer door
(`switchboard.act.deliver`, and `worker_api_answer.refusal` that every addressed answer reads) now refuses words
whose entry is bound to ANOTHER question — or to this one in another generation — whatever reading carries them (a
yes, a change, a datum, an aside): nothing taken, nothing handed to its worker, nothing absorbed into a parked
errand; the question stays open, never a «no». An abstention never vetoes (a typed entry abstains today), outside a
run nothing is vetoed (a tap names its card's own question), and a binding that cannot be read vetoes nothing.

Exact sequences by an injected clock: two questions, the model names the older one (every reading, the literal
route); a typed entry with the question only spoken; two screens; two voices in a row; a new generation under the
same id; a fragment towards a parked start question; one entry retried by another door; a tap; `bound` raising.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest

from conversation.manager.before_model import observation
from nucleo.circuit import asked_last, asker
from nucleo.cli import worker_api, worker_api_answer
from nucleo.conversation_host import acts_tasks, routing
from nucleo.switchboard import act, board


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def time(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.t - 900.0


def _p(n: int) -> dict:
    return {"key": f"r-{n}", "dispatch": "", "title": f"send {n}", "state": board.WAITING,
            "question": f"Shall I send {n}?", "ask_id": f"ask-{n}", "since": n}


@pytest.fixture
def two(monkeypatch):
    """Two rows waiting on their consent question; what the door was handed is recorded, nothing runs."""
    c = _Clock()
    monkeypatch.setattr(asked_last, "time", c)
    monkeypatch.setattr(asked_last, "_conv", lambda: "acct-1")
    asked_last.reset()
    procs, entries, taken, absorbed = [_p(1), _p(2)], {"ask-1": {}, "ask-2": {}}, [], []
    monkeypatch.setattr(board, "open_processes", lambda: procs)
    monkeypatch.setattr(asker, "artefact", lambda key: {"ask_id": f"ask-{key[-1]}", "question": "Shall I?",
                                                        "consent": "worker"})
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: taken.append((a, t)) or True)
    monkeypatch.setattr(worker_api_answer, "_entry", lambda a: entries.get(a))
    monkeypatch.setattr(act, "_aside", lambda a, t: taken.append((a, "aside")) or True)
    monkeypatch.setattr(act, "_absorbed", lambda p, t: absorbed.append(p["ask_id"]) or True)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
    yield c, procs, entries, taken, absorbed
    asked_last.reset()


def _ask(c: _Clock, ask_id: str, *, endpoint: str = "holder", gen: str = "") -> None:
    key = asked_last.deliver(ask_id, endpoint=endpoint, start=c.t, gen=gen)
    c.t += 2.0
    asked_last.close(key, asked_last.WHOLE, end=c.t)


def _entry(c: _Clock, iv: str, endpoint: str = "holder") -> None:
    c.t += 1.0
    asked_last.began(c.t, iv=iv, endpoint=endpoint)


@contextmanager
def _run(iv: str, words: str = "yes"):
    token = observation.set({"iv": iv, "words": words, "run": f"run-{iv}", "calls": {}})
    try:
        yield
    finally:
        observation.reset(token)


def _say(monkeypatch, row: str, words: str, **verdict):
    monkeypatch.setitem(routing._last, "said", words)
    return acts_tasks._say({"task": row, **verdict})


@pytest.mark.parametrize("verdict", [{}, {"reads": "answers"}, {"reads": "changes"}, {"reads": "neither"},
                                     {"is": "yes"}])
def test_words_bound_to_the_last_question_never_reach_the_older_one(two, monkeypatch, verdict):
    c, _procs, _e, taken, absorbed = two
    _ask(c, "ask-1")
    _ask(c, "ask-2")
    _entry(c, "iv-1")
    with _run("iv-1"):
        r = _say(monkeypatch, "r-1", "yes", **verdict)
        assert taken == [] and absorbed == [], "his words, bound to the last question, answered the older one"
        assert r.status == "failed" and not r.data.get("declined"), "a vetoed answer became a no"
        assert _say(monkeypatch, "r-2", "yes", **verdict).status == "ok" and [a for a, _ in taken] == ["ask-2"]


def test_the_literal_route_takes_nothing_for_another_question(two, monkeypatch):
    c, procs, _e, taken, _a = two
    _ask(c, "ask-1")
    _ask(c, "ask-2")
    _entry(c, "iv-1")
    monkeypatch.setattr(routing, "_heard_last", lambda: procs[0])     # the old reader still names the older one
    with _run("iv-1"):
        assert routing.answered("yes") is None and taken == [], "the literal route answered a question not his"


def test_a_typed_entry_the_binding_abstains_on_is_taken_as_before(two, monkeypatch):
    c, _procs, _e, taken, _a = two
    _ask(c, "ask-1")                                       # spoken only
    _entry(c, "iv-typed", endpoint="text:client-1")
    assert asked_last.bound("iv-typed") is None
    with _run("iv-typed"):
        assert _say(monkeypatch, "r-1", "yes").status == "ok" and taken == [("ask-1", "yes")], \
            "an abstention vetoed: a typed yes is lost until its surface is bound"


def test_two_screens(two, monkeypatch):
    c, _procs, _e, taken, _a = two
    _ask(c, "ask-1", endpoint="phone")
    _entry(c, "iv-laptop", endpoint="laptop")              # nothing was presented on the laptop: abstains
    with _run("iv-laptop"):
        assert _say(monkeypatch, "r-1", "yes").status == "ok"
    _ask(c, "ask-2", endpoint="")                          # a question for every screen
    _entry(c, "iv-laptop-2", endpoint="laptop")
    with _run("iv-laptop-2"):
        assert _say(monkeypatch, "r-1", "yes").status == "failed"
    assert [a for a, _ in taken] == ["ask-1"]


def test_two_voices_in_a_row_each_answers_its_own(two, monkeypatch):
    c, _procs, _e, taken, _a = two
    _ask(c, "ask-1")
    _entry(c, "iv-1")
    _ask(c, "ask-2")
    _entry(c, "iv-2")
    with _run("iv-1"):                                     # the run of the FIRST voice, late: its own question
        assert _say(monkeypatch, "r-1", "yes").status == "ok"
    with _run("iv-2"):
        assert _say(monkeypatch, "r-1", "yes").status == "failed", "the second voice answered the first question"
    assert taken == [("ask-1", "yes")]


def test_a_new_generation_under_the_same_id_is_not_the_one_presented(two, monkeypatch):
    c, _procs, entries, taken, _a = two
    _ask(c, "ask-1", gen="g1")
    _entry(c, "iv-1")
    entries["ask-1"] = {"gen": "g2"}                       # the question changed after it was presented
    with _run("iv-1"):
        assert _say(monkeypatch, "r-1", "yes").status == "failed" and taken == []
        entries["ask-1"] = {"gen": "g1"}
        assert _say(monkeypatch, "r-1", "yes").status == "ok"
        entries["ask-1"] = {}                              # no generation declared: the id alone, as before
        assert _say(monkeypatch, "r-1", "yes").status == "ok"


def test_a_fragment_bound_elsewhere_is_never_absorbed_into_a_parked_start(two, monkeypatch):
    c, _procs, _e, taken, absorbed = two
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: False)   # the door would not take a fragment
    _ask(c, "ask-1")
    _ask(c, "ask-2")
    _entry(c, "iv-frag")
    with _run("iv-frag", "and also to"):
        assert act.deliver(_p(1), "and also to", reads=act.CHANGES) is False
        assert absorbed == [], "a fragment bound to another question joined a parked errand"
        assert act.deliver(_p(2), "and also to", reads=act.CHANGES) is True and absorbed == ["ask-2"]


def test_one_entry_retried_by_another_door_is_refused_by_each(two, monkeypatch):
    c, procs, entries, taken, _a = two
    _ask(c, "ask-1")
    _ask(c, "ask-2")
    _entry(c, "iv-1")
    monkeypatch.setattr(routing, "_heard_last", lambda: procs[0])
    entries["ask-1"] = {"state": "pending"}
    with _run("iv-1"):
        assert routing.answered("yes") is None
        assert _say(monkeypatch, "r-1", "yes").status == "failed"
        assert _say(monkeypatch, "r-1", "yes", reads="neither").status == "failed"
        assert worker_api_answer.refusal("ask-1", "yes", addressed=True) == worker_api_answer.ELSEWHERE
    assert taken == []


def test_a_tap_outside_a_run_is_never_vetoed(two):
    c, _procs, entries, taken, _a = two
    _ask(c, "ask-1")
    _ask(c, "ask-2")
    _entry(c, "iv-1")
    entries["ask-1"] = {"state": "pending"}
    assert act.deliver(_p(1), "", proven="yes") is True and taken == [("ask-1", "")]
    assert worker_api_answer.refusal("ask-1", None, 0, addressed=True) != worker_api_answer.ELSEWHERE


def test_a_binding_that_cannot_be_read_vetoes_nothing(two, monkeypatch):
    c, _procs, _e, taken, _a = two
    _ask(c, "ask-2")
    _entry(c, "iv-1")
    monkeypatch.setattr(asked_last, "bound", lambda iv: (_ for _ in ()).throw(RuntimeError("register gone")))
    with _run("iv-1"):
        assert _say(monkeypatch, "r-1", "yes").status == "ok" and taken == [("ask-1", "yes")]
