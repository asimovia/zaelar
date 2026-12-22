"""A figure with no source is read, or its sentence is left out (D11, the operator's decision 2026-11-25, node 13.193).

With the numbers gate in shadow, two figures are still acted on: one the model DECLARED as a datum it read whose value
is in no source at all, and an IDENTIFIER it did not declare — a phone, an account, a code — that no source holds. One
round asks it to read the figure or say it will look it up; still none, only that sentence leaves, the language's line
goes in its place, and the rest goes out. General knowledge it did not declare — a year, a height — goes out untouched,
annotated; a phone he said, or a declared figure whose value is in sight under a stale citation, is no invention.
"""
from __future__ import annotations

from conversation.ports import UNCLAIMED, Done, ToolCall, ToolResult
from conversation.store.memory import MemoryStore
from conversation.testing.fakes import FixedWords
from conversation.testing.scripted_model import reply
from conversation.types import Evidence
from nucleo.conversation_host import boot, figures
from tests.conversation.unit.convkit import Harness


def _c(value, ev_id):
    return {"entity": "", "period": "", "metric": "", "direction": "", "value": value, "evidence_id": ev_id}


def _h(store, rounds, declared=False):
    """`declared`: the case of a figure the model declared, built and OFF from the factory, turned on."""
    h = Harness(store, grace=False, shadow=True)
    h.conv.words, h.conv.figures = FixedWords(), boot.readers()["figures"]
    if declared:
        was = h.conv.prefs
        h.conv.prefs = lambda key, default: True if key == "cut_unsourced_declared" else was(key, default)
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
    h = _h(store, rounds, declared=True)
    h.tools.answers["market_data"] = ToolResult("ok", {}, (Evidence("ev_r", "search", numbers=(7.7,)),))
    assert _said(h) == ["w_mide 7.7"]
    assert [p["cases"] for p in _commands(h, "figures_round")] == [["a"]] and not _commands(h, "figures_cut")


def test_still_with_no_source_only_its_sentence_leaves(store):
    h = _h(store, [[reply("w_hola. w_mide 7.7. w_adios", [_c(7.7, "ev_x")]), Done()]], declared=True)
    assert _said(h) == ["w_hola. w_adios. w_looked_up"]
    assert len(_commands(h, "figures_round")) == 1 and _commands(h, "figures_cut")[0]["figures"] == [7.7]
    assert _commands(h, "figures_cut")[0]["sentences"] == 1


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
    h = _h(store, [[reply("w_mide 7.7", [_c(7.7, "ev_x")]), Done()]], declared=True)
    assert _said(h) == ["w_looked_up"]


def test_the_hosts_sentences_end_at_a_mark_before_a_space_or_the_end():
    assert figures.sentences("Mide 3.5 metros. Su número es el 611 00 01 11. ¿Algo más?") == [
        "Mide 3.5 metros.", "Su número es el 611 00 01 11.", "¿Algo más?"]
    # A known limit, kept on purpose (no table of abbreviations): «Sr.» before a space ends a sentence early.
    assert figures.sentences("El Sr. García viene.") == ["El Sr.", "García viene."]


def test_a_number_or_a_date_is_no_identifier():
    assert figures.identifiers("3.223.000 · 1,5 · 2026-11-25 · 25.11.2026 · 1889") == ()


def test_a_range_is_no_identifier_and_goes_out_untouched(store):
    said = "w_la guerra (1936-1939), la temporada 2020-2021, de 9.00-14.00 y entre 1.000-2.000 euros"
    assert figures.identifiers(said) == () and figures.identifiers("611-000-777") == ("611000777",)
    h = _h(store, [[reply(said, **{UNCLAIMED: 4}), Done()]])
    assert _said(h) == [said] and not _commands(h, "figures_round")
    assert figures.identifiers("+34 611 00 07 77") == ("34611000777",)


def test_from_the_factory_a_declared_figure_is_not_acted_on(store):
    h = _h(store, [[reply("w_son 51", [_c(51, "ev_x")]), Done()]])          # «17 times 3», declared, not derived
    assert _said(h, "w_17 por 3") == ["w_son 51"] and not _commands(h, "figures_round")


def test_a_declared_figure_said_as_a_person_says_it_has_its_source(store):
    read = [[ToolCall("c1", "market_data", {"q": "w1"}), Done()], [reply("w_casi 5 km", [_c(5, "ev_d")]), Done()]]
    h = _h(store, read, declared=True)
    h.tools.answers["market_data"] = ToolResult("ok", {}, (Evidence("ev_d", "search", numbers=(4.8,)),))
    assert _said(h) == ["w_casi 5 km"] and not _commands(h, "figures_round")    # 4.8 read, «almost 5» said


def test_a_phone_is_read_however_it_is_written_in_the_reply_and_in_its_source():
    for written in ("611.00.07.77", "611-000-777", "(611) 00 07 77", "611 00 07 77"):
        h = _h(MemoryStore(), [[reply(f"w_llama al {written}. w_vale", **{UNCLAIMED: 1}), Done()]])
        assert _said(h) == ["w_vale. w_looked_up"], written                 # invented, whatever its dress
        h = _h(MemoryStore(), [[reply(f"w_apuntado el {written}", **{UNCLAIMED: 1}), Done()]])
        assert _said(h, "w_es el 611-000-777") == [f"w_apuntado el {written}"], written   # his, however written
    h = _h(MemoryStore(), [[reply("w_apuntado el +34 611 00 07 77", **{UNCLAIMED: 1}), Done()]])
    assert _said(h, "w_es el 611000777") == ["w_apuntado el +34 611 00 07 77"]          # with its prefix: his


def test_a_phone_an_act_answered_is_backed_as_a_read_answer_is(store):
    """INI-103-T5: a contact's card opened by an act answers its phone; saying it is no invention. Only reads kept
    their evidence, so the reply «there she is, with her phone» was cut to «I'll look that figure up»."""
    rounds = [[ToolCall("a", "agenda_add", {"what": "w1"})],
              [reply("w_ahi esta, su numero es 611 00 01 11", **{UNCLAIMED: 1}), Done()]]
    h = _h(store, rounds)
    h.tools.answers["agenda_add"] = ToolResult("ok", {"done": "met"},
                                               (Evidence("ev_a", "widget:contactos", identifiers=("611000111",)),))
    assert _said(h) == ["w_ahi esta, su numero es 611 00 01 11"]
    assert not _commands(h, "figures_round") and not _commands(h, "figures_cut")
