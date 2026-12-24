"""N new sends of one errand are ONE act, ONE question, ONE outbox row of N parts (V2-965, CRIT-C23).

P1 gave the batch shape to `reply {replies:[…]}` only. Live, three new mails of one errand went as separate calls and
the worker asked about one of them. `send_to {sends:[{contact, text, subject?}]}` now takes the same shape, built from
the same pieces (`replies.send_parts`, `replies.shown`, `sent.outbox_parts`): every person resolved before anything
leaves, one question naming each person with her text (`send_ready_confirm_many`), one row `sent` only when all N
are. One `send_to` to one person keeps T2b's `send_ready_confirm` line untouched.

Varied: three people by mail; one of them unknown (the whole batch refused, nothing queued, before any question);
the worker's exit door asks the one question. Invented people only.

Disarm: queue each part as its own order (`outbox_parts` skipped) → `test_a_batch_of_sends_is_one_row_of_n_parts`
goes red.
"""
from __future__ import annotations

import pytest

from i18n import langs
from nucleo.workers import exit_gate
from widgets import contract, store as wstore
from widgets.mensajeria import data as md

PEOPLE = [("Quinn Lee", "quinn@example.com"), ("Rowan Pike", "rowan@example.com"), ("Sam Hill", "sam@example.com")]


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    from widgets.contactos import data as cd
    for name, addr in PEOPLE:
        assert cd.apply_action("add_contact", {"name": name, "email": addr}).get("ok")
    db = md.load_db()
    db["platforms"] = {"email": {"status": "connected"}}
    wstore.save("mensajeria", db)
    return md


def _batch(*names: str) -> dict:
    names = names or tuple(n for n, _a in PEOPLE)
    return {"sends": [{"contact": n, "text": f"hello {n.split()[0]}", "subject": "test"} for n in names]}


def _leave(payload: dict):
    from types import SimpleNamespace
    from nucleo.circuit import ledger
    # a worker's task has its ledger row: the door reads its decisions there before it asks (2817ea917)
    rec = SimpleNamespace(task_id="t9", uid=ledger.born("t9", "send three mails"), playbook_chosen="message", started=0, depth=0, trace_id="",
                          surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)
    return exit_gate.leave(rec, "widget_data", {"widget_id": "mensajeria", "action": "send_to", "payload": payload})


def test_a_batch_of_sends_is_one_question_naming_each_person_with_her_text(box):
    q = exit_gate.ready_question("mensajeria", "send_to", _batch())
    assert q and q.count("?") == 1, q
    for name, _a in PEOPLE:
        assert name in q and f"hello {name.split()[0]}" in q, (name, q)
    ex = _leave(_batch())
    assert ex.question == q, ex


def test_one_send_keeps_the_one_send_line(box):
    q = exit_gate.ready_question("mensajeria", "send_to", {"contact": "Quinn Lee", "text": "hi"})
    assert q == langs.spec("en").send_ready_confirm.format(who="Quinn Lee (email)", text="hi", when=""), q


def test_a_batch_of_sends_is_one_row_of_n_parts(box):
    from widgets.messages import sent
    out = box.apply_action("send_to", _batch())
    assert out["ok"] and out["result"]["sends"] == 3, out
    db = box.load_db()
    ref = out["result"]["ref"]
    assert len(db["pending_send"]) == 3 and {o["ref"] for o in db["pending_send"]} == {ref}
    rows = [r for r in db["outbox"] if r["ref"] == ref]
    assert len(db["outbox"]) == 1 and rows[0]["parts"] == 3 and rows[0]["state"] == "queued", db["outbox"]
    for _n, addr in PEOPLE[:2]:
        sent.outbox_settle(db, ref, True, part=f"email|{addr}")
    assert rows[0]["state"] == "queued" and rows[0]["done"] == 2, "two of three is not the order sent"
    sent.outbox_settle(db, ref, True, part=f"email|{PEOPLE[2][1]}")
    assert rows[0]["state"] == "sent"


def test_one_unresolved_person_refuses_the_whole_batch(box):
    bad = _batch("Quinn Lee", "Nobody Known", "Sam Hill")
    refused = contract.would_refuse("mensajeria", "send_to", bad)
    assert refused and refused.get("part") == 1 and "slot" not in refused, refused
    out = box.apply_action("send_to", bad)
    assert out["ok"] is False and not box.load_db().get("pending_send") and not box.load_db().get("outbox")


def test_the_consent_pieces_read_each_person_and_the_channel(box):
    from widgets.mensajeria import consent_hooks
    assert consent_hooks.recipients_of("send_to", _batch()) == [n for n, _a in PEOPLE]
    assert consent_hooks.consent_scope("send_to", _batch()) == {"class": "messaging.send_new@email"}


def test_disarm_each_part_its_own_order_is_seen(box, monkeypatch):
    from widgets.messages import sent
    monkeypatch.setattr(sent, "outbox_parts", lambda *a, **k: None)
    out = box.apply_action("send_to", _batch())
    row = next(r for r in box.load_db()["outbox"] if r["ref"] == out["result"]["ref"])
    assert not row.get("parts"), "the batch test cannot see a row that does not wait on its N parts"
