"""The same act under another field name is ONE question (node 2.1890, V2-950 §3).

«Vacía la lista compras» arrived once as `{list: "compras"}` and once as `{name: "compras"}`: the declared field was
folded only for the synonyms the alias table knew, `list` had none, and `_same_act` compared `list` against "" — two
acts, two questions. The alias table now folds `name` and `listId` into a declared `list` (never where the action
declares `name` itself), so the second call reuses the open question. ES and EN list names.
"""
from __future__ import annotations

import pytest

from nucleo.conversation_host import acts_widget
from widgets import contract
from tests.agent_headless.unit.switchboard.test_the_same_act_asked_again_is_one_question import _open, asks  # noqa: F401
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import ran  # noqa: F401
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import door  # noqa: F401


@pytest.mark.parametrize("action", ["clear_list", "delete_list"])
@pytest.mark.parametrize("alt", ["name", "listId"])
def test_a_list_named_under_a_synonym_is_folded_into_list(action, alt):
    assert contract.fold_aliases("agenda", action, {alt: "compras"}).get("list") == "compras"
    assert contract.fold_aliases("agenda", action, {"list": "compras", alt: "otra"})["list"] == "compras", \
        "the declared field it sent wins"


def test_an_action_that_declares_name_keeps_it():
    assert "list" not in contract.fold_aliases("agenda", "add_list", {"name": "compras"})


@pytest.mark.parametrize("name", ["compras", "Groceries"])
@pytest.mark.parametrize("action", ["clear_list", "delete_list"])
def test_the_same_list_act_under_name_then_list_is_one_question(ran, asks, action, name):
    first = acts_widget._ask("agenda", action, {"list": name})
    again = acts_widget._ask("agenda", action, {"name": name})
    assert first.status == "ok" and again.status == "ok", (first.data, again.data)
    assert again.data["ask_id"] == first.data["ask_id"] and len(_open("agenda", action)) == 1
