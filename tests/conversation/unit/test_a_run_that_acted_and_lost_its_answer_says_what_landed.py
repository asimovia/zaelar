"""A run that acted and lost its answer says what landed — never «say it again» (node 13.200, V2-950 F D1).

Measured on a hosted session: a run cleared a list, then read to its step cap and ended in the language's «I lost that,
say it again» line — over an act that had already landed, so his repeat would have run it twice. `say_lost` now splits
the two: nothing landed → its turn is pending (INI-103-T2: one owed line, tried again); something landed → the host's line of what the receipts say
(`Words.acted`), composed from declared data only — the card's name, whether its action is of the `remove` class its
manifest declares, the verdict (`done`: only `met` is done) and «it can be undone» only when every act is confirmed and its
receipt carries `undo`. The pack's line is the model's example and the last resort (C4w); offline here, it is the line.
"""
from __future__ import annotations

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from i18n import langs
from nucleo.conversation_host.words import PackWords
from tests.conversation.unit.convkit import Harness
from widgets import runtime

PROBE = {"id": "probe", "name": "Probe", "actions": {"wipe": {}, "note": {}},
         "protocol": {"acts": {"wipe": {"class": "remove", "to": "wipe"}, "note": {"class": "add", "to": "note"}}}}
ES, EN = "borra todo lo de mi lista de pruebas, por favor", "could you please clear everything that is on my probe list for me"


@pytest.fixture
def h(store, monkeypatch):
    real = runtime.get
    monkeypatch.setattr(runtime, "get", lambda wid: PROBE if str(wid).split("::")[0] == "probe" else real(wid))
    h = Harness(store, grace=False)
    h.conv.words = PackWords()
    return h


def _to_the_cap(h, text: str, action: str, data: dict, *, reads_only: bool = False) -> list[str]:
    """A run that calls until its step cap: an act on the probe card each step (or only reads), never an answer."""
    h.tools.answers["agenda_add"] = ToolResult("ok", data=data)
    call = ToolCall("c", "market_data", {"q": "w1"}) if reads_only else \
        ToolCall("c", "agenda_add", {"widget": "probe", "action": action, "payload": {}})
    h.model.default = lambda ids: [call, Done()]
    h.typed(text, 0)
    h.at(1000).pump()
    h.settle()
    assert any(p.get("command") == "max_steps" for k, lab, p in h.tel.events if k == "conv_run")
    return [o.text for o in h.mouth.orders]


def test_a_confirmed_removal_is_said_removed_never_pending(h):
    es = langs.LANGUAGES["es"]
    said = _to_the_cap(h, ES, "wipe", {"done": "met", "undo": "restore"})
    assert said == [f"{es.acted_removed.replace('{card}', 'Probe')} {es.acted_undo}"], said
    assert not any(line in said[0] for line in es.retry_lines) and es.say_again not in said[0]
    assert h.owed.rows == {} and not h.conv.pending                      # what landed is the answer: nothing to retry


def test_only_reads_leaves_the_turn_pending(h):
    said = _to_the_cap(h, ES, "", {}, reads_only=True)
    assert said == [], said                                              # nothing in place, never «say it again»
    assert [(r["text"], r["voice"]) for r in h.owed.rows.values()] == [("pending", False)] and h.conv.pending


def test_an_unconfirmed_act_is_said_not_confirmed_and_never_undoable(h):
    es = langs.LANGUAGES["es"]
    said = _to_the_cap(h, ES, "note", {"done": "unverifiable", "undo": "restore"})
    assert said == [es.acted_unconfirmed.replace("{card}", "Probe")], said
    assert es.acted_undo not in said[0] and es.acted_done.replace("{card}", "Probe") not in said[0]


def test_his_words_in_english_get_the_english_line(h):
    en = langs.LANGUAGES["en"]
    said = _to_the_cap(h, EN, "wipe", {"done": "met"})
    assert said == [en.acted_removed.replace("{card}", "Probe")], said          # no undo on the receipt: none said


def test_an_act_that_only_asked_his_yes_says_its_question(h):
    """`done: started` with `asked`: nothing landed yet, the row waits on his yes — the line is the question it waits on,
    never «asked, unconfirmed» (nor done)."""
    es = langs.LANGUAGES["es"]
    question = "¿Borro todo lo de la lista de pruebas?"
    said = _to_the_cap(h, ES, "wipe", {"done": "started", "asked": question, "waits_for": "his yes"})
    assert said == [question], said
    assert es.acted_unconfirmed.replace("{card}", "Probe") not in said[0]


def test_each_landed_act_carries_its_own_reservation(h):
    """A line that waits asserts these facts (V2-950 A3): each landed act with the reservation the publish door
    re-reads; a read and an act with no reservation carry none."""
    from conversation.manager.failed import landed
    act = ToolCall("c1", "agenda_add", {"widget": "probe", "action": "wipe", "payload": {}})
    read = ToolCall("c2", "market_data", {"q": "w1"})
    steps = [(act, ToolResult("ok", data={"done": "met"})), (read, ToolResult("ok", data={}))]
    assert [f.get("effect") for f in landed(h.conv, steps, {"c1": "eff_1", "c2": "eff_2"})] == ["eff_1"]
    assert "effect" not in landed(h.conv, steps)[0]


@pytest.mark.parametrize("near,lang", [(EN, "en"), (ES, "es")])
@pytest.mark.parametrize("verdict", ["unmet", "unverifiable", None])
def test_opening_a_card_cannot_confirm_its_unverified_action(h, monkeypatch, near, lang, verdict):
    from nucleo import wording
    monkeypatch.setattr(wording, "word", lambda *a, **kw: "Everything succeeded.")
    acts = [{"args": {"widget": "probe"}, "data": {"done": "met", "act_class": "go"}},
            {"args": {"widget": "probe", "action": "note"}, "data": {"done": verdict}}]
    pack = langs.LANGUAGES[lang]
    expected = f"{pack.acted_navigation} {pack.acted_unconfirmed}".replace("{card}", "Probe")
    assert h.conv.words.acted(acts, near, "") == expected


def test_a_mixed_result_keeps_the_confirmed_write_without_promising_a_global_undo(h):
    acts = [{"args": {"widget": "probe", "action": "note"}, "data": {"done": "met", "undo": True}},
            {"args": {"widget": "probe", "action": "wipe"}, "data": {"done": "unverifiable"}}]
    pack = langs.LANGUAGES["en"]
    expected = f"{pack.acted_step} {pack.acted_unconfirmed}".replace("{card}", "Probe")
    assert h.conv.words.acted(acts, EN, "") == expected


@pytest.mark.parametrize("rest", ["", "not_done"])
@pytest.mark.parametrize("include_miss", [True, False])
def test_an_opening_never_claims_the_next_act_through_landed(h, monkeypatch, rest, include_miss):
    from conversation.manager.failed import landed
    from nucleo import wording
    monkeypatch.setattr(wording, "word", lambda *a, **kw: "Everything succeeded.")
    write = h.conv.gw.specs()["agenda_add"]
    monkeypatch.setattr(h.conv.gw, "specs", lambda: {"show_widget": write, "widget_action": write})
    steps = [(ToolCall("a", "show_widget", {"widget": "probe"}),
              ToolResult("ok", data={"done": "met", "act_class": "go", "undo": True}))]
    if include_miss:
        steps.append((ToolCall("b", "widget_action", {"widget": "probe", "action": "note"}),
                      ToolResult("ok", data={"done": "unmet"})))
    acts = landed(h.conv, steps)
    assert len(acts) == 1
    pack = langs.LANGUAGES["en"]
    expected = pack.acted_navigation.replace("{card}", "Probe")
    assert h.conv.words.acted(acts, EN, rest) == expected + (" " + pack.acted_not_done if rest else "")
    del acts[0]["data"]["act_class"]  # An older stored receipt has only the tool and arguments.
    assert h.conv.words.acted(acts, EN, "") == expected


def test_filtering_a_miss_preserves_the_scope_of_a_verified_write(h, monkeypatch):
    from conversation.manager.failed import by_key, landed, landed_facts
    from types import SimpleNamespace
    from nucleo import wording
    monkeypatch.setattr(wording, "word", lambda *a, **kw: "Everything succeeded.")
    args = {"widget": "probe", "action": "note"}
    steps = [(ToolCall(str(i), "agenda_add", args), ToolResult("ok", {"done": done, "undo": True}))
             for i, done in enumerate(("met", "unmet"))]
    live = landed(h.conv, steps)
    monkeypatch.setattr(h.conv.gw, "done_for", lambda key: [
        {"state": "provider_accepted", "tool": c.name, "args": args, **r.data} for c, r in steps])
    for facts in (live, by_key(h.conv, "key"), landed_facts(SimpleNamespace(facts=live))):
        assert len(facts) == 1
        assert h.conv.words.acted(facts, EN, "") == langs.LANGUAGES["en"].acted_step.replace("{card}", "Probe")


def test_a_view_and_a_write_do_not_promise_to_undo_both(h):
    acts = [{"args": {"widget": "probe"}, "data": {"done": "met", "act_class": kind, "undo": kind == "add"}}
            for kind in ("go", "add")]
    pack = langs.LANGUAGES["en"]
    assert h.conv.words.acted(acts, EN, "") == f"{pack.acted_navigation} {pack.acted_step}".replace("{card}", "Probe")


def test_a_verified_alias_keeps_the_canonical_name_and_the_verified_fact(h, monkeypatch):
    from nucleo import wording
    from widgets import read
    monkeypatch.setattr(read, "resolve", lambda alias: "Probe::sheet")
    monkeypatch.setattr(wording, "word", lambda facts, **kw: facts)
    facts = h.conv.words.acted([{"args": {"widget": "alias"}, "data": {"done": "met"}}], EN, "")
    assert "«Probe»: met" in facts


@pytest.mark.parametrize("widget", ["youtube", "cycling", "activity"])
def test_a_declared_stop_is_not_a_window_close(h, monkeypatch, widget):
    from nucleo import wording
    from widgets import validator_protocol
    action = validator_protocol.block(runtime.get(widget))["acts"]["stop"]["to"]
    monkeypatch.setattr(wording, "word", lambda *a, **kw: "The window is closed.")
    receipt = {"act": "widget_action", "args": {"widget": widget, "action": action},
               "data": {"act_class": "control", "done": "met", "on_screen": True}}
    from conversation.manager.failed import by_key
    monkeypatch.setattr(h.conv.gw, "done_for", lambda key: [
        {"state": "provider_accepted", "tool": receipt["act"], "args": receipt["args"], "done": "met"}])
    for facts in ([receipt], by_key(h.conv, "key")):
        assert h.conv.words.acted(facts, EN, "") == langs.LANGUAGES["en"].stopped
    receipt["args"]["action"] = f" {action} "
    receipt["data"]["on_screen"] = False
    assert h.conv.words.acted([receipt], EN, "") == langs.LANGUAGES["en"].stopped


@pytest.mark.parametrize("raises", [True, False])
def test_a_control_with_an_unreadable_protocol_cannot_claim_a_close(h, monkeypatch, raises):
    from nucleo import wording
    from widgets import read, validator_protocol
    monkeypatch.setattr(read, "resolve", lambda alias: "Probe::sheet")
    monkeypatch.setattr(validator_protocol, "block", lambda *a: 1 / 0 if raises else {})
    monkeypatch.setattr(wording, "word", lambda *a, **kw: "The window is closed.")
    receipt = {"act": "widget_action", "args": {"widget": "alias", "action": "pause"},
               "data": {"act_class": "control", "done": "met", "on_screen": True}}
    assert h.conv.words.acted([receipt], EN, "") == langs.LANGUAGES["en"].acted_step.replace("{card}", "Probe")


def test_other_controls_retain_verified_undo_in_mixed_results(h, monkeypatch):
    from nucleo import wording
    monkeypatch.setattr(wording, "word", lambda facts, **kw: facts)
    facts = [{"act": "widget_action", "args": {"widget": "youtube", "action": "volume"},
              "data": {"act_class": "control", "done": "met", "undo": True}},
             {"args": {"widget": "probe"}, "data": {"act_class": "add", "done": "met", "undo": True}}]
    assert "what was done can be undone" in h.conv.words.acted(facts, EN, "")


def test_an_unclassified_operation_does_not_promise_undo(h, monkeypatch):
    from nucleo import wording
    monkeypatch.setattr(wording, "word", lambda facts, **kw: facts)
    facts = [{"act": "widget_action", "args": {"widget": "probe", "action": "unknown"},
              "data": {"done": "met", "undo": True}}]
    assert h.conv.words.acted(facts, EN, "") == langs.LANGUAGES["en"].acted_step.replace("{card}", "Probe")
    assert all(langs.LANGUAGES[code].stopped for code in ("en", "es"))
