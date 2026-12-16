"""The same message to the same chat leaves once.

Two tasks of his held the same message — one by `send_to`, one by a draft sent by name, their texts apart by a closing
mark. Both ran on his one answer, and it left twice. The queue, the last step every send shares, never queues the same
message twice (`outbound.queue._same`): the same words, or the same files, to the same chat inside the card's own
window (`prefs.same_send_s`). Later, the same words are a new message; what he types himself is his to repeat.
"""
from __future__ import annotations

import pytest

TEXT = "See you at five, Quinn."
SAME = "see you at  five, quinn"          # the same words: case, spacing and the closing mark apart
TO = {"contact": "Quinn", "channel": "telegram"}


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    cd.apply_action("add_contact", {"name": "Quinn", "email": "quinn@example.com"})
    cd.apply_action("set_channel", {"contactId": cd.load_db()["contacts"][0]["id"], "platform": "telegram",
                                    "handle": "@quinn"})
    return md


# ── the queue: the last step never queues it twice ─────────────────────────────────────────────────────────────────
def test_the_same_message_by_two_acts_is_queued_once_and_the_second_follows_the_first(box):
    from widgets.contract import ORDER_REF
    from widgets.messages import sent
    first = box.apply_action("send_to", {**TO, "text": TEXT})
    box.apply_action("draft", {**TO, "text": SAME})
    again = box.apply_action("send_draft", {"contact": "Quinn", ORDER_REF: "w_ref-2"})
    ref = first["result"]["ref"]
    assert again["ok"] and again.get("already_sent") and again["ref"] == ref, again
    db = box.load_db()
    assert [o["ref"] for o in db["pending_send"]] == [ref] and not db.get("drafts")
    assert sent.outbox_settle(db, ref, True)                              # the connector's receipt of the first
    assert {r["ref"]: r["state"] for r in db["outbox"]} == {ref: "sent", "w_ref-2": "sent"}, db["outbox"]


def test_other_words_another_chat_or_a_later_moment_are_queued(box):
    from widgets.messages.outbound import queue
    box.apply_action("send_to", {**TO, "text": TEXT})
    assert not box.apply_action("send_to", {**TO, "text": "w_other words"})["result"].get("already_sent")
    assert not box.apply_action("send_to", {"contact": "Quinn", "channel": "email", "text": TEXT})["result"].get("already_sent")
    db = box.load_db()
    db["recent_sent"] = [{**r, "at": r["at"] - queue.same_send_s() - 1} for r in db["recent_sent"]]
    box.store.save("mensajeria", db)
    assert not box.apply_action("send_to", {**TO, "text": TEXT})["result"].get("already_sent"), "a new message"
    assert len(box.load_db()["pending_send"]) == 4


def test_a_send_that_failed_is_sent_again_and_what_he_types_is_his_to_repeat(box):
    from widgets.messages import sent
    ref = box.apply_action("send_to", {**TO, "text": TEXT})["result"]["ref"]
    db = box.load_db()
    assert sent.outbox_settle(db, ref, False, "w_link down")
    box.store.save("mensajeria", db)
    assert not box.apply_action("send_to", {**TO, "text": TEXT})["result"].get("already_sent")
    db = box.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    box.store.save("mensajeria", db)
    chat = {"platform": "telegram", "chatId": "@quinn"}
    for ref in ("w_k1", "w_k2"):                                          # his own hand on the card's box, twice
        assert box.apply_action("send_draft", {"ref": ref, "text": "ok", "chat": chat})["ok"]
    assert [o["text"] for o in box.load_db()["pending_reply"]] == ["ok", "ok"]


def test_a_new_message_sent_twice_with_the_draft_screens_button_is_queued_twice(box):
    """The draft screen's «Send» is his own hand too: the same words to the same chat, twice, leave twice."""
    for _ in range(2):
        r = box.apply_action("compose", {"to": "Quinn", "channel": "telegram", "text": "ok", "send": True})
        assert r["ok"] and not r.get("already_sent"), r
    assert [o["text"] for o in box.load_db()["pending_send"]] == ["ok", "ok"]
    box.apply_action("draft", {**TO, "text": "ok"})                       # the same words by an order nobody typed
    assert box.apply_action("send_draft", {"contact": "Quinn"}).get("already_sent")


def test_disarmed_the_queue_takes_it_twice(box, monkeypatch):
    from widgets.messages.outbound import queue
    monkeypatch.setattr(queue, "just_sent", lambda *a, **k: None)
    box.apply_action("send_to", {**TO, "text": TEXT})
    box.apply_action("send_to", {**TO, "text": SAME})
    assert len(box.load_db()["pending_send"]) == 2


# ── by voice there is one way to send ──────────────────────────────────────────────────────────────────────────────
def test_the_manager_writes_no_message_and_is_offered_one_way_to_send():
    """Measured 2026-11-25: «tell X…» became `draft` — the manager wrote the text itself — and then `send_draft`, and,
    corrected, both again: two tasks for one message. Writing a message for somebody is WORK, a step of the worker
    that drives the task: no act that writes or sends one is the manager's own, and the two draft acts say what they
    are for beside their names. Disarmed (`draft` declared direct again), the manager runs it itself."""
    from widgets import actions, brief, runtime
    acts = runtime.get("mensajeria")["actions"]
    for name in ("draft", "send_draft", "send_to", "reply", "forward"):
        assert not actions.direct(acts[name], name, acts), f"{name} is run by the manager"
    cold = brief._offered_action_names(acts, screen=None)
    assert {"draft(task)", "send_to(task)", "send_draft(task)", "reply(task)"} <= set(cold), cold
    front = brief._offered_action_names(acts, hints=True, screen="thread")
    hints = {n.split("(")[0].strip(): n for n in front}
    assert "send_to" in hints["draft"] and "send_to" in hints["send_draft"] and "ONE task" in hints["send_to"], front
    assert actions.direct({**acts["draft"], "direct": True}, "draft", acts)


@pytest.mark.parametrize("send", [False, True])
def test_a_missing_draft_never_becomes_a_new_message(box, send):
    result = box.apply_action("compose", {"key": "gone", "to": "Quinn", "channel": "telegram",
                                          "text": TEXT, "send": send})
    assert not result["ok"] and result["error"] == "no_draft"
    assert not box.load_db().get("pending_send") and not box.load_db().get("drafts")


def test_a_new_composition_keeps_the_order_reference_from_the_screen(box):
    result = box.apply_action("compose", {"to": "Quinn", "channel": "telegram", "text": TEXT,
                                          "send": True, "ref": "w_order"})
    assert result["ok"] and box.load_db()["pending_send"][0]["ref"] == "w_order"
