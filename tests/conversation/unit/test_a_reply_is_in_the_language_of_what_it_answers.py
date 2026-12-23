"""A reply is in the language of what it answers, and he is never called by the assistant's name (node 13.98, V2-941,
v3.1 B7j — the corpus's R15).

The English corpus answered in Spanish 72 times (R15 3 → 36), most with no read at all, and called him «Johnny» — the
assistant's own name. The STATE the manager gave the model was the OLD turn's composed block: Spanish headings, Spanish
instructions to the model, a copy of the conversation in Spanish, and «Te llamas Johnny.» under «who is in front of
you». Now:
  · HIM is what the memory knows of him that is not the conversation, as FACTS with plain labels — the old composer is never
    read: no heading, no instruction, no copy of the conversation; the widgets by id; the tasks as facts;
  · the host's fixed lines are said in the language of the words they answer (the engine's own es/en reading of his
    batch), else the operator's, then English.
"""
from __future__ import annotations


import pytest

from tests.conversation.unit.convkit import Harness


@pytest.fixture
def memory_facts(monkeypatch):
    from memory import api as memory
    monkeypatch.setattr(memory, "state", lambda: {"treatment": "w_tu", "location": "w_city", "operator_name": "Quinn",
                                                    "mission": "w_mission"})   # the agent's identity: never STATE
    monkeypatch.setattr(memory, "critical_facts", lambda limit=8: ["w_allergy"])
    monkeypatch.setattr(memory, "tastes", lambda limit=6: ["w_taste"])
    monkeypatch.setattr(memory, "salient_long", lambda limit=8, max_chars=800: [
        {"id": 2, "text": "le gusta el café solo", "kind": "fact"}, {"id": 1, "text": "w_errand", "kind": "request"}])

    def never(*a, **k):
        raise AssertionError("the old turn's composed block is read")
    monkeypatch.setattr(memory, "compose_state", never)


def test_state_is_facts_with_plain_labels_never_the_old_prompt(memory_facts):
    from nucleo.conversation_host import memory_read
    text = memory_read._him(500).text
    assert text.splitlines() == ["location: w_city", "treatment: w_tu", "critical: w_allergy", "tastes: w_taste",
                                 "known: le gusta el café solo"]     # salient by id, not rank; an errand is TIMELINE's


def test_widgets_and_tasks_are_facts_by_id(monkeypatch):
    from nucleo.conversation_host import memory_read
    from nucleo import surfaces
    from tests.on_screen import show
    monkeypatch.setattr(surfaces, "recent_widget_ids", lambda: ["agenda", "weather"])
    from widgets import runtime
    monkeypatch.setattr(runtime, "catalog", lambda: [{"id": "agenda", "whenToUse": "w_days"}, {"id": "weather"}])
    show("desktop:t", ["agenda"], full="agenda")
    assert memory_read._on_screen().splitlines()[0] == "screen@computer (this turn): open agenda · front agenda · full screen agenda"
    assert memory_read._on_screen().splitlines()[-1] == "used lately: weather"
    from widgets import brief                      # what each widget is: the prefix's index, by id
    assert [line.split(" — ")[0] for line in brief.index()] == ["agenda", "weather"]
    from nucleo import queue                       # INI-078 S3: OPEN, his tasks by #number with plain labels
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))
    job = queue.add("worker", "w_job")
    queue.signal(job, "start", by="pulse")
    queue.signal(job, "progress", by="owner", phase="w_step", progress={"done": 2, "total": 5})
    n = __import__("memory.tasks_store", fromlist=["x"]).task_get(job)["num"]
    assert memory_read._open().splitlines()[0] == f"#{n} · worker · running · w_job · step 2/5 · w_step"


def test_a_fixed_line_is_in_the_language_of_his_words(monkeypatch):
    from i18n import langs
    from nucleo.conversation_host.words import PackWords
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec("es"))      # the operator's: Spanish
    en, es = langs.spec("en").unverified_fact, langs.spec("es").unverified_fact
    assert en != es
    assert PackWords().line("unverified_fact", near="what is the weather in the city today") == en
    assert PackWords().line("unverified_fact", near="qué tiempo hace hoy en la ciudad") == es
    assert PackWords().line("unverified_fact") == es                              # nothing to read: the operator's


def test_the_manager_hands_his_words_to_the_fixed_line(store):
    seen = []

    class _Words:
        def line(self, key, near=""):
            seen.append((key, near))
            return "w_honest"
    from conversation.ports import Done, ToolCall, ToolResult
    from conversation.testing.scripted_model import reply
    from conversation.types import Evidence
    bad = [{"entity": "", "period": "", "metric": "", "direction": "", "value": 999.0, "evidence_id": "ev_t"}]
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["market_data"] = ToolResult("ok", {}, (Evidence("ev_t", "search", numbers=(1.0,)),))
    rounds = [[ToolCall("c1", "market_data", {}), Done()], [reply("w9 999", bad), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 1)]     # a figure it cannot back: the honest line
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert ("unverified_fact", "w1 w2") in seen and [o.text for o in h.mouth.orders] == ["w_honest"]
