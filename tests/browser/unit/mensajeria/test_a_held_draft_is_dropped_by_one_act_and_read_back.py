"""A held draft is dropped by ONE act the manager is offered, `discard_draft`, named by whom it goes to — and its end
state is read back from the card (the draft is gone from `held`), so «done» is met or unmet, never «unverifiable».

The class: «get rid of those two drafts» had no act to reach. `discard_draft` was a row verb, hidden from the manager,
and the OPEN row of a held draft carries no verbs; the only name left was `cancel_send`, which stops a send SCHEDULED
for later. On this backed card the act was queued to the owner, found nothing scheduled, and its refusal reached
nobody: the receipt said `queued` + `unverifiable`, he was told both drafts were gone, and both stayed. Generic by
construction: WhatsApp and email, a name and a chat id, one draft and two.
"""
from __future__ import annotations

import pytest

from widgets import store as wstore
from widgets.mensajeria import data
from widgets.messages import held


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    people = {"Rowan Pike": {"ok": True, "platform": "whatsapp", "chatId": "chat-rowan-invented", "name": "Rowan Pike"},
              "Quinn Abara": {"ok": True, "platform": "whatsapp", "chatId": "chat-quinn-invented", "name": "Quinn Abara"},
              "quinn@example.com": {"ok": True, "platform": "email", "to": "quinn@example.com", "name": "quinn@example.com"}}
    monkeypatch.setattr(data._outbound, "resolve_target", lambda payload=None: dict(people[payload["contact"]]))
    yield


def _two_held():
    assert data.apply_action("draft", {"contact": "Rowan Pike", "text": "See you at four"})["ok"]
    assert data.apply_action("draft", {"contact": "Quinn Abara", "text": "Nos vemos mañana"})["ok"]
    assert sorted(r["to"] for r in held.held(data.load_db())) == ["Quinn Abara", "Rowan Pike"]


def _read_back(action: str, payload: dict):
    """The act's declared end state, filled with its payload and read where it lives — what its receipt says."""
    from nucleo.circuit import spec, verify
    tpl = spec._fill(spec.template_of("mensajeria", action), payload)
    assert tpl is not None, f"{action} declares no end state that its payload can fill"
    return verify.check(tpl)


def test_the_manager_is_offered_one_act_to_drop_a_held_draft():
    from nucleo.conversation_host.acts_widget import _offered
    from widgets import actions as wactions, runtime
    offered = _offered("mensajeria")
    assert "discard_draft" in offered, "a held draft must be droppable by an act the manager can call"
    spec = (runtime.get("mensajeria") or {})["actions"]["discard_draft"]
    assert wactions.direct(spec, "discard_draft", runtime.get("mensajeria")["actions"]), "one call that ends in itself"
    assert "draft" in str(spec.get("hint") or "")[:60] and "contact" in spec["payload"]
    assert "discard_draft" in str(offered["cancel_send"].get("hint") or "")[:60], "cancel_send points away from drafts"


@pytest.mark.parametrize("named", ["Rowan", "chat-rowan-invented"])
def test_a_named_draft_is_dropped_and_its_end_state_reads_met(named):
    _two_held()
    assert data.answer_action("discard_draft", {"contact": named}).get("ok") is not False, "not vetoed before the queue"
    out = data.apply_action("discard_draft", {"contact": named})
    assert out["ok"], out
    assert [r["to"] for r in held.held(data.load_db())] == ["Quinn Abara"], "only the named draft goes"
    assert _read_back("discard_draft", {"contact": named}) is True
    assert _read_back("discard_draft", {"contact": "Quinn"}) is not True, "a draft still held reads unmet"


def test_his_open_row_id_names_the_draft_and_an_email_draft_goes_the_same_way():
    assert data.apply_action("draft", {"contact": "quinn@example.com", "subject": "Thursday", "text": "Ten works."})["ok"]
    key = held.held(data.load_db())[0]["key"]
    assert data.apply_action("discard_draft", {"key": f"mensajeria:{key}"})["ok"], "the id OPEN shows him is the key"
    assert held.held(data.load_db()) == []
    assert _read_back("discard_draft", {"key": key}) is True


def test_unnamed_with_two_held_asks_which_and_drops_nothing():
    _two_held()
    for door in (data.answer_action, data.apply_action):
        out = door("discard_draft", {})
        assert out["ok"] is False and out.get("asks") == "which", out
    assert len(held.held(data.load_db())) == 2


def test_cancel_send_over_a_held_draft_is_refused_before_the_queue_never_told_done():
    _two_held()
    out = data.answer_action("cancel_send", {"contact": "Rowan Pike"})
    assert out and out["ok"] is False and out.get("use") == "discard_draft", out
    assert len(held.held(data.load_db())) == 2, "the read-only veto writes nothing"
    assert data.answer_action("cancel_send", {"contact": "Nobody Here"})["error"] == "nothing_scheduled"
