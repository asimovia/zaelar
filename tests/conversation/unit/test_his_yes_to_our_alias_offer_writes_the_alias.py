"""His yes to our alias offer writes the alias; a naming is an alias, never a rule (INI-103-T4).

Live: he said who a person was and that she «should already have an alias». The model stored a RULE (`set_rule`) and
asked in text «is it her, shall I set X as her alias?» without flagging the line as an offer. His «yes, that's her»
reached `set_alias`, and the "did he ask?" reader read his words alone (`offered: false`): `unclear`, twice. The bare
`{"reason": "unclear"}` came back to the model, which told him «the widget refuses it».

The class: whether our line offered work was the model's own flag (`offers`); when it left it out, his yes had
nothing to answer. Now an edit is read against our last line said before his words, whole (`route.suggestion(None)`),
whatever the model flagged; the refusal says what it means (`outbox.WHY`); and `set_rule` says that how he NAMES a
person is `contactos.set_alias`. What an acceptance STARTS (`start_task`) still follows the flagged suggestion, by
identity: our last line is never a task's goal on its own.
"""
from __future__ import annotations

import asyncio
import re

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from nucleo.conversation_host import acts_widget, route, routing
from nucleo.request import asked
from tests.conversation.unit.convkit import Harness

OFFER = "w_Es Marcos Ibáñez, de tu agenda. ¿Le pongo «Marquitos» de alias?"
YES = "w_Sí, efectivamente, es él"


@pytest.fixture
def heard(monkeypatch):
    monkeypatch.setattr(route, "_last_said", dict(route._last_said))
    monkeypatch.setattr(routing, "_last", {})
    return routing.HostRoute()


def _set_alias(monkeypatch) -> dict:
    """`set_alias` at its door, with the reader replaced: what it was asked, and with what."""
    from nucleo.acts import frontend
    from widgets import actions as wactions
    seen: dict = {}
    monkeypatch.setattr(acts_widget, "_widget_target",
                        lambda args: ("contactos", "set_alias", {"contactId": "w_c1", "alias": "w_marquitos"}))
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a: wactions.FAST)

    def read(words, act, **kw):
        seen.update(words=words, act=act, **kw)
        return asked.NOT_REQUESTED
    monkeypatch.setattr(asked, "read", read)
    seen["result"] = asyncio.run(acts_widget.widget_act({"widget": "contactos", "action": "set_alias"}, "x1"))
    return seen


def test_an_edit_reads_his_yes_against_our_last_line_whether_or_not_the_model_flagged_it(heard, monkeypatch):
    """Disarm: read the edit against the flagged suggestion again (`take_suggestion`) → no offer reaches it → red."""
    route.ours(OFFER, "a")                                 # no `suggest`: the model left `offers` out
    asyncio.run(heard.take("owner", YES))
    seen = _set_alias(monkeypatch)
    assert (seen["act"], seen["target"], seen["suggestion"]) == (asked.EDIT, "contactos.set_alias", OFFER)
    assert seen["result"].data["reason"] == asked.NOT_REQUESTED
    assert routing.take_suggestion() == "", "an unflagged line became something an acceptance starts"


def test_a_line_of_ours_said_before_his_previous_words_window_is_no_offer(heard, monkeypatch):
    route.ours(OFFER, "a")
    route._last_said["at"] -= asked.BEFORE_S + 1
    asyncio.run(heard.take("owner", YES))
    assert _set_alias(monkeypatch)["suggestion"] == ""


def test_an_edit_he_did_not_ask_for_tells_the_model_to_ask_him_never_that_a_widget_refused(store):
    """Disarm: drop the attach in `manager/act._tool` → the model reads a bare `unclear` → red."""
    from conversation.gateway.outbox import WHY
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("failed", data={"reason": asked.UNCLEAR, "action": "set_alias"})
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"n": "w1"}), Done()] if len(h.model.calls) < 2
                                   else [reply("w_ok"), Done()])
    h.typed(YES, 0)
    h.settle(3000)
    (result,) = [res for call, res in h.model.calls[-1].prompt.steps if call.call_id == "c1"]
    assert result.data["why"] == WHY[asked.UNCLEAR] == WHY[asked.NOT_REQUESTED]
    assert "widget" not in result.data["why"] and "Ask him" in result.data["why"]


def test_how_he_names_a_person_points_to_an_alias_act_that_exists():
    """`set_rule`'s description sends a naming to an act; that act is declared, as the door names it."""
    from nucleo.conversation_host.declared import declared
    from widgets import runtime
    named = re.findall(r"\b([a-z]+)\.([a-z_]+) on", declared()["acts"]["set_rule"]["about"])
    assert named == [("contactos", "set_alias")]
    for wid, action in named:
        assert action in (runtime.get(wid) or {}).get("actions", {}), (wid, action)


# ── his yes is to THAT act: a sibling of its collection is not what he accepted (INI-103-T4, E2E) ──────────────────
# Live, on a copy of a real agenda: his yes to the alias offer was read `requested`; the alias was refused (another
# contact goes by that word), and the model merged two contacts with the same yes — any edit of `contacts` matched.

@pytest.mark.parametrize("picked, target, expected", [
    ("contactos.merge_contacts", "contactos.set_alias", asked.NOT_REQUESTED),
    ("contactos.set_alias", "contactos.merge_contacts", asked.NOT_REQUESTED),
    ("contactos.split_contact", "contactos.merge_contacts", asked.REQUESTED),     # one declared act, two variants
    ("contactos.update_contact", "contactos.set_alias", asked.REQUESTED),       # a sibling of the SAME act still is
])
def test_a_yes_read_for_one_declared_act_never_authorizes_another(monkeypatch, picked, target, expected):
    """Disarm: compare by (widget, class, collection) again → the merge rides on his yes to the alias → red."""
    monkeypatch.setattr(asked, "_ask", lambda system, user: picked)
    assert asked.read(YES, asked.EDIT, target=target, suggestion=OFFER) == expected


def test_an_alias_another_contact_already_goes_by_asks_which_and_writes_nothing():
    """Disarm: the refusal without `asks: which` → the answer's other acts run (the merge) → red."""
    from widgets.contactos import naming_actions
    db = {"contacts": [{"id": "w_c1", "name": "w_Marcos Ibáñez", "aliases": []},
                       {"id": "w_c2", "name": "w_Marquitos", "aliases": []}]}
    got = naming_actions._a_set_alias("set_alias", {"contactId": "w_c1", "alias": "w_Marquitos"}, "", db, [], 0)
    assert got["ok"] is False and got.get("asks") == "which"
    assert db["contacts"][0]["aliases"] == []
