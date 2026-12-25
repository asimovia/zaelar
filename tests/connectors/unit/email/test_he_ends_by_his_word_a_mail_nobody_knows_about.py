"""V2-981-T4: he was asked about a mail nobody knows about, and what he answers is an act of the host: he counts it as sent, or drops it.

By the doors the present core uses (`apply_action`, `would_refuse`, `spec_call`, the copy it reads), with the pilot of email and the test
mailbox. Nobody real, and nothing outside this machine.
"""
from __future__ import annotations

import pytest

from tests.connectors.unit.email.test_a_mail_of_a_widget_leaves_once_and_he_hears_how_it_went import ANA, BO, PILOT, world  # noqa: F401
from widgets import store, validator_protocol
from widgets._host import outbox as O
from widgets._host.bridge import catalog, doubts, sends
from widgets.contract import SELECTOR_MISSING


def _shown(world) -> list[dict]:
    """What the core reads of the card."""
    return store.load("email", {})["_outbox"]


def _two(world) -> tuple[str, str]:
    return world.unknown("loses the text"), world.unknown("loses the text", order="o2", subject="the invoice", to=[BO])


@pytest.mark.parametrize("act, word", [("count_as_sent", "counted"), ("discard_unconfirmed", "dropped")])
@pytest.mark.parametrize("said", [{}, {"id": "hello"}, {"id": "HELLO"}])
def test_the_only_one_there_is_ends_by_his_word(world, act, word, said):
    id = world.unknown("loses the text")
    assert [(r["id"], r["what"], r["who"]) for r in _shown(world)] == [(id, "hello", ANA)]
    assert world.live.would_refuse(act, said) is None and world.live.spec_call(act, said) == (act, {"id": [id]})
    got = world.live.apply_action(act, said)
    assert got["ok"] and got["n"] == 1 and (world.state(id), world.live.rows.outbox.read(id)["error"]) == (O.ENDED, word)
    assert _shown(world) == [] and world.box.left == [], "what the core reads afterwards to know it was done; and nothing left"


@pytest.mark.parametrize("act, says", [("count_as_sent", "No sé si llegó"), ("discard_unconfirmed", "No lo reenvío; si llegó a salir")])
def test_the_host_says_which_it_ended_and_never_that_it_arrived(world, act, says, monkeypatch):
    monkeypatch.setattr("i18n.runtime.active_code", lambda: "es")
    world.unknown("loses the text")
    before, got = len(world.heard), world.live.apply_action(act, {})
    [told] = world.heard[before:]
    assert "«hello»" in told and ANA in told and says in told and "hello" not in str(got), "the host tells him, not the model"


@pytest.mark.parametrize("said", [{}, {"id": "the holidays"}])
def test_with_several_or_one_he_did_not_name_it_asks_which_and_ends_none(world, said):
    those = _two(world)
    for ask in (world.live.would_refuse, world.live.apply_action):
        got = ask("discard_unconfirmed", said)
        assert got["error"] == SELECTOR_MISSING and got["asks"] == "which" and "hello" in got["message"] and "the invoice" in got["message"]
    assert [world.state(i) for i in those] == [O.UNCERTAIN] * 2


def test_the_only_one_is_not_ended_when_he_names_another(world):
    id = world.unknown("loses the text")
    assert world.live.apply_action("discard_unconfirmed", {"id": "the holidays"})["error"] == SELECTOR_MISSING and world.state(id) == O.UNCERTAIN


def test_of_several_only_the_one_he_names_ends(world):
    first, second = _two(world)
    assert world.live.apply_action("count_as_sent", {"id": "the invoice"})["ok"]
    assert (world.state(first), world.state(second)) == (O.UNCERTAIN, O.ENDED) and [r["id"] for r in _shown(world)] == [first]


@pytest.mark.parametrize("said", [["hello", "the invoice"], ["the invoice", "hello", "hello"]])
def test_several_he_names_end_at_once_and_each_is_said(world, said):
    those = _two(world)
    before, got = len(world.heard), world.live.apply_action("discard_unconfirmed", {"id": said})
    [told] = world.heard[before:]
    assert got["ok"] and got["n"] == 2 and "hello" in told and "the invoice" in told
    assert [world.state(i) for i in those] == [O.ENDED] * 2


def test_one_wrong_name_among_several_ends_none(world):
    those = _two(world)
    got = world.live.apply_action("discard_unconfirmed", {"id": ["hello", "the holidays"]})
    assert got["error"] == SELECTOR_MISSING and [world.state(i) for i in those] == [O.UNCERTAIN] * 2


def test_two_called_the_same_are_told_apart_by_who_they_were_for(world):
    first, second = world.unknown("loses the text"), world.unknown("loses the text", order="o2", to=[BO])
    got = world.live.apply_action("discard_unconfirmed", {"id": "hello"})
    assert got["error"] == SELECTOR_MISSING and [ANA in o or BO in o for o in got["options"]] == [True, True]
    assert world.live.apply_action("discard_unconfirmed", {"id": got["options"][1]})["ok"] and world.state(first) == O.UNCERTAIN


def test_with_none_in_doubt_nothing_is_ended_and_it_says_so(world):
    waits, left = world.ask(), world.ask("o2")
    world.yes(left), world.beat()
    for ask in (world.live.would_refuse, world.live.apply_action):
        assert ask("discard_unconfirmed", {})["error"] == "none_in_doubt"
        assert ask("discard_unconfirmed", {"id": left})["error"] == "none_in_doubt"
    assert (world.state(waits), world.state(left)) == (O.PREPARED, O.ACCEPTED)


def test_a_mail_sent_again_is_one_and_both_tries_end(world):
    id = world.unknown("loses the text")
    new = world.again(id)
    world.box.cut = "loses the text"
    world.yes(new), world.beat()
    assert world.state(new) == O.UNCERTAIN and [r["id"] for r in _shown(world)] == [id]
    assert world.live.apply_action("discard_unconfirmed", {})["ok"] and (world.state(id), world.state(new)) == (O.ENDED, O.ENDED)


def test_while_its_second_try_is_on_its_way_it_is_not_ended_and_says_so(world):
    id = world.unknown("loses the text")
    world.yes(world.again(id))
    got = world.live.apply_action("discard_unconfirmed", {})
    assert got["error"] == "on_its_way" and got["message"] and world.state(id) == O.UNCERTAIN


def test_the_core_reads_his_words_before_it_ends_one():
    """The gate is the one there is for a change of what is his. A class out of it would let the model end one by itself."""
    from conversation.ports import TRANSIENT
    from nucleo.request import asked
    man = catalog.manifest(PILOT)
    assert not validator_protocol.problem(man)
    for act in doubts.ENDS:
        assert "ref" not in man["actions"][act] and man["actions"][act]["types"] == {doubts.KEY: "list"}
        assert man["protocol"]["acts"][act]["class"] in asked.CHANGES - TRANSIENT and man["actions"][act]["direct"]
        assert man["protocol"]["acts"][act]["collection"] == "_outbox" in man["collections"]
        assert man["collections"]["_outbox"]["prefix"] == "ema", "its rows are named as every id of the widget"


def test_only_a_widget_that_sends_by_a_road_has_them(monkeypatch):
    from widgets import paths
    timer = catalog.manifest(paths.contract_dir("timer"))
    assert not doubts.ENDS.keys() & timer["actions"].keys() and "_outbox" not in timer["collections"]
    monkeypatch.setattr(sends, "ROADS", set())
    assert not doubts.ENDS.keys() & catalog.manifest(PILOT)["actions"].keys()


def test_a_worker_does_not_end_one(monkeypatch):
    """Nobody reads his words at a worker's door: one told to delete a mail ended one in doubt."""
    from nucleo.cli import worker_policy
    monkeypatch.setattr("nucleo.acts.frontend.declared_actions", lambda wid: catalog.manifest(PILOT)["actions"])
    shut = {a: worker_policy.operator_only({"widget_id": "email", "action": a}) for a in (*doubts.ENDS, "discard_draft")}
    assert shut == {**dict.fromkeys(doubts.ENDS, True), "discard_draft": False}


def test_they_are_offered_only_while_there_is_one(world, monkeypatch, tmp_path):
    """By the catalogue the core reads, which is kept in memory: it is read again when the first comes and when the last ends."""
    from widgets import brief, paths, runtime
    read = lambda: brief._offered_action_names(paths.manifest(str(PILOT))["actions"], screen=None)  # noqa: E731
    again = []
    monkeypatch.setattr(runtime, "invalidate", lambda: again.append(1))
    assert not doubts.ENDS.keys() & set(read())
    world.unknown("loses the text")
    assert doubts.ENDS.keys() <= set(read()) and len(again) == 1
    world.unknown("loses the text", order="o2")
    assert len(again) == 1
    for _ in range(2):
        world.live.apply_action("discard_unconfirmed", {"id": [_shown(world)[0]["id"]]})
    assert not doubts.ENDS.keys() & set(read()) and len(again) == 2
    man = catalog.manifest(PILOT, False)
    assert not validator_protocol.problem(man) and all(man["actions"][a]["done_when"] for a in doubts.ENDS)


def test_every_turn_reads_that_one_waits_for_his_word(world, monkeypatch):
    """The question may have been only on a screen: the core reads what waits from the widget, by the door it has for that."""
    from nucleo import pending_work
    from widgets import hooks, runtime
    monkeypatch.setattr(runtime, "catalog", lambda: [{"id": "email"}])
    monkeypatch.setattr(hooks, "may_have", lambda *_: True)
    monkeypatch.setattr(hooks, "call", lambda wid, name, **_: getattr(world.live, name)())
    read = lambda: (pending_work.forget_cache(), pending_work.rows())[1]  # noqa: E731
    assert read() == []
    id = world.unknown("loses the text")
    [row] = read()
    assert row["id"] == f"email:{id}" and all(w in row["title"] for w in ("hello", "unknown if sent", *doubts.ENDS))
    assert world.live.would_refuse("count_as_sent", {"id": [row["id"]]}) is None, "it may be named as that line names it"
    world.live.apply_action("discard_unconfirmed", {})
    assert read() == []


def test_what_only_the_screen_does_is_not_offered_to_the_voice():
    man = catalog.manifest(PILOT)
    assert man["actions"]["save_draft"]["internal"] and "save_draft" in man["protocol"]["internal"] and "save_draft" not in man["protocol"]["acts"]


def test_the_words_of_the_host_are_in_both_languages():
    import json
    from pathlib import Path
    for code in ("es", "en"):
        said = json.loads((Path(store.__file__).parents[1] / "i18n" / "genesis" / code / "ui.json").read_text(encoding="utf-8"))
        assert all(said[f"widgets.host.{k}"] for k in ("none_in_doubt", "on_its_way", "no_subject", *doubts.ENDS))
