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


@pytest.mark.parametrize("act, word", [("count_as_sent", "counted"), ("drop_mail", "dropped")])
@pytest.mark.parametrize("said", [{}, {"mail": "hello"}, {"mail": "HELLO"}])
def test_the_only_one_there_is_ends_by_his_word(world, act, word, said):
    id = world.unknown("loses the text")
    assert _shown(world) == [{"id": id, "what": "hello", "who": ANA}]
    assert world.live.would_refuse(act, said) is None and world.live.spec_call(act, said) == (act, {"mail": id})
    got = world.live.apply_action(act, said)
    assert got["ok"] and got["what"] == "hello" and (world.state(id), world.live.rows.outbox.read(id)["error"]) == (O.ENDED, word)
    assert _shown(world) == [] and world.box.left == [], "what the core reads afterwards to know it was done; and nothing left"
    assert "not known" in got["did"] or "may have left" in got["did"], "it is never said that it arrived, or that it did not"


@pytest.mark.parametrize("said", [{}, {"mail": "the holidays"}])
def test_with_several_or_one_he_did_not_name_it_asks_which_and_ends_none(world, said):
    those = _two(world)
    for ask in (world.live.would_refuse, world.live.apply_action):
        got = ask("drop_mail", said)
        assert got["error"] == SELECTOR_MISSING and got["asks"] == "which" and "hello" in got["message"] and "the invoice" in got["message"]
    assert [world.state(i) for i in those] == [O.UNCERTAIN] * 2


def test_the_only_one_is_not_ended_when_he_names_another(world):
    id = world.unknown("loses the text")
    assert world.live.apply_action("drop_mail", {"mail": "the holidays"})["error"] == SELECTOR_MISSING and world.state(id) == O.UNCERTAIN


def test_of_several_only_the_one_he_names_ends(world):
    first, second = _two(world)
    assert world.live.apply_action("count_as_sent", {"mail": "the invoice"})["ok"]
    assert (world.state(first), world.state(second)) == (O.UNCERTAIN, O.ENDED) and [r["id"] for r in _shown(world)] == [first]


def test_two_called_the_same_are_told_apart_by_who_they_were_for(world):
    first, second = world.unknown("loses the text"), world.unknown("loses the text", order="o2", to=[BO])
    got = world.live.apply_action("drop_mail", {"mail": "hello"})
    assert got["error"] == SELECTOR_MISSING and [ANA in o or BO in o for o in got["options"]] == [True, True]
    assert world.live.apply_action("drop_mail", {"mail": got["options"][1]})["ok"] and world.state(first) == O.UNCERTAIN


def test_with_none_in_doubt_nothing_is_ended_and_it_says_so(world):
    waits, left = world.ask(), world.ask("o2")
    world.yes(left), world.beat()
    for ask in (world.live.would_refuse, world.live.apply_action):
        assert ask("drop_mail", {})["error"] == "none_in_doubt"
        assert ask("drop_mail", {"mail": left})["error"] == "none_in_doubt"
    assert (world.state(waits), world.state(left)) == (O.PREPARED, O.ACCEPTED)


def test_a_mail_sent_again_is_one_and_both_tries_end(world):
    id = world.unknown("loses the text")
    new = world.again(id)
    world.box.cut = "loses the text"
    world.yes(new), world.beat()
    assert world.state(new) == O.UNCERTAIN and [r["id"] for r in _shown(world)] == [id]
    assert world.live.apply_action("drop_mail", {})["ok"] and (world.state(id), world.state(new)) == (O.ENDED, O.ENDED)


def test_while_its_second_try_is_on_its_way_it_is_not_ended_and_says_so(world):
    id = world.unknown("loses the text")
    world.yes(world.again(id))
    got = world.live.apply_action("drop_mail", {})
    assert got["error"] == "on_its_way" and got["message"] and world.state(id) == O.UNCERTAIN


def test_the_core_reads_his_words_before_it_ends_one():
    """The gate is the one there is for a change of what is his. A class out of it would let the model end one by itself."""
    from conversation.ports import TRANSIENT
    from nucleo.request import asked
    man = catalog.manifest(PILOT)
    assert not validator_protocol.problem(man)
    for act in doubts.ENDS:
        assert man["protocol"]["acts"][act]["class"] in asked.CHANGES - TRANSIENT and man["actions"][act]["direct"]
        assert man["protocol"]["acts"][act]["collection"] == "_outbox" in man["collections"]


def test_only_a_widget_that_sends_by_a_road_has_them(monkeypatch):
    from widgets import paths
    timer = catalog.manifest(paths.contract_dir("timer"))
    assert not doubts.ENDS.keys() & timer["actions"].keys() and "_outbox" not in timer["collections"]
    monkeypatch.setattr(sends, "ROADS", set())
    assert not doubts.ENDS.keys() & catalog.manifest(PILOT)["actions"].keys()


def test_what_only_the_screen_does_is_not_offered_to_the_voice():
    man = catalog.manifest(PILOT)
    assert man["actions"]["save_draft"]["internal"] and "save_draft" in man["protocol"]["internal"] and "save_draft" not in man["protocol"]["acts"]


def test_the_words_of_the_host_are_in_both_languages():
    import json
    from pathlib import Path
    for code in ("es", "en"):
        said = json.loads((Path(store.__file__).parents[1] / "i18n" / "genesis" / code / "ui.json").read_text(encoding="utf-8"))
        assert all(said[f"widgets.host.{k}"] for k in ("none_in_doubt", "on_its_way", "no_subject"))
