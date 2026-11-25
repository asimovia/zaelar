"""A figure with no source is read, or its sentence is left out (D11, the operator's decision 2026-11-25, node 13.193).

With the numbers gate in shadow, two figures are still acted on: one the model DECLARED as a datum it read whose value
is in no source at all, and an IDENTIFIER it did not declare — a phone, an account, a code — that no source holds. One
round asks it to read the figure or say it will look it up; still none, only that sentence leaves, the language's line
goes in its place, and the rest goes out. General knowledge it did not declare — a year, a height — goes out untouched,
annotated; a phone he said, or a declared figure whose value is in sight under a stale citation, is no invention.
"""
from __future__ import annotations

from conversation.ports import UNCLAIMED, Done, ToolCall, ToolResult
from conversation.testing.fakes import FixedWords
from conversation.testing.scripted_model import reply
from conversation.types import Evidence
from nucleo.conversation_host import boot, figures
from tests.conversation.unit.convkit import Harness


def _c(value, ev_id):
    return {"entity": "", "period": "", "metric": "", "direction": "", "value": value, "evidence_id": ev_id}


def _h(store, rounds):
    h = Harness(store, grace=False, shadow=True)
    h.conv.words, h.conv.figures = FixedWords(), boot.readers()["figures"]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    return h


def _said(h, typed="w1"):
    h.typed(typed, 0)
    h.settle(2000)
    return [o.text for o in h.mouth.orders]


def _commands(h, name):
    return [p for k, lab, p in h.tel.events if p.get("command") == name]


def test_a_declared_figure_with_no_source_gets_one_round_and_goes_out_once_read(store):
    rounds = [[reply("w_mide 7.7", [_c(7.7, "ev_x")]), Done()],
              [ToolCall("c1", "market_data", {"q": "w1"}), Done()],
              [reply("w_mide 7.7", [_c(7.7, "ev_r")]), Done()]]
    h = _h(store, rounds)
    h.tools.answers["market_data"] = ToolResult("ok", {}, (Evidence("ev_r", "search", numbers=(7.7,)),))
    assert _said(h) == ["w_mide 7.7"]
    assert [p["cases"] for p in _commands(h, "figures_round")] == [["a"]] and not _commands(h, "figures_cut")


def test_still_with_no_source_only_its_sentence_leaves(store):
    h = _h(store, [[reply("w_hola. w_mide 7.7. w_adios", [_c(7.7, "ev_x")]), Done()]])
    assert _said(h) == ["w_hola. w_adios. w_looked_up"]
    assert len(_commands(h, "figures_round")) == 1 and _commands(h, "figures_cut")[0]["figures"] == [7.7]


def test_an_invented_phone_it_did_not_declare_is_the_same(store):
    h = _h(store, [[reply("w_llama al 611 00 01 11. w_vale", **{UNCLAIMED: 1}), Done()]])
    assert _said(h) == ["w_vale. w_looked_up"]
    assert _commands(h, "figures_cut")[0]["cases"] == ["b"]


def test_general_knowledge_it_did_not_declare_goes_out_untouched_and_annotated(store):
    said = "w_terminada en 1889, mide 330 metros y su ciudad tiene 2.103.000"     # a number, never an identifier
    h = _h(store, [[reply(said, **{UNCLAIMED: 3}), Done()]])
    assert _said(h) == [said]
    assert not _commands(h, "figures_round") and [p for k, lab, p in h.tel.events if lab == "claims_unsourced"]


def test_a_phone_he_said_and_a_value_in_sight_under_a_stale_citation_are_no_invention(store):
    h = _h(store, [[reply("w_apuntado el 600 123 456 y los 7.7", [_c(7.7, "ev_gone")], **{UNCLAIMED: 1}), Done()]])
    assert _said(h, "w_mi numero 600123456 y 7.7") == ["w_apuntado el 600 123 456 y los 7.7"]
    assert not _commands(h, "figures_round") and not _commands(h, "figures_cut")


def test_a_reply_that_was_only_that_sentence_is_the_line(store):
    h = _h(store, [[reply("w_mide 7.7", [_c(7.7, "ev_x")]), Done()]])
    assert _said(h) == ["w_looked_up"]


def test_the_hosts_sentences_end_at_a_mark_before_a_space_or_the_end():
    assert figures.sentences("Mide 3.5 metros. Su número es el 611 00 01 11. ¿Algo más?") == [
        "Mide 3.5 metros.", "Su número es el 611 00 01 11.", "¿Algo más?"]
    # A known limit, kept on purpose (no table of abbreviations): «Sr.» before a space ends a sentence early.
    assert figures.sentences("El Sr. García viene.") == ["El Sr.", "García viene."]
