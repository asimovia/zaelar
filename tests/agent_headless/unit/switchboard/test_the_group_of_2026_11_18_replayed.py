"""«Create a WhatsApp group with her called Shopping list», replayed on what his engine did on 2026-11-18 (V2-931).

What he lived, read from that session's timeline: a question about a message already sent was still open, and his
order for the group fell into it — the router's own reason said «new request» and its number said 1; the group's task
then crossed the message door, which asked every act that leaves the same way: three times «the message for her is
written — shall I send it?», for a group; his «consider it confirmed» given with the order was read as no go-ahead
«to send»; his «yes, create it, go ahead» to the worker's own question was not read at all at the door; and when the
group was finally created he heard «the message is sent».

Each station, through the real code:

  · the router: a chunk the judge calls NEW is nobody's, whatever number came with it;
  · the exit door: a group with people he named asks ONCE (sensitive since 2026-11-22) — its OWN question, never
    the message's; born with a first message it is a send and asks ONCE, the same way;
  · his go-ahead: what he ANSWERED on the row is read with the order, and the judge is told what the act is;
  · the lines: a group's start, go-ahead and receipt are told as what he asked for, never as «the message»;
  · a request whose act already landed never asks about it nor runs it again.

Invented names only. Disarmed where it says so.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from nucleo.events import vocabulary as voc
from nucleo.request import send_errand, send_receipt
from nucleo.workers import exit_gate, exit_risk

GROUP = {"platform": "whatsapp", "name": "Shopping list", "members": ["Odile Varga"]}
CALL = {"widget_id": "mensajeria", "action": "create_group", "payload": GROUP}


@pytest.fixture
def world(tmp_path, monkeypatch):
    from nucleo import consent, his_words, untrusted
    from nucleo.workers.prompts import playbook
    from widgets import contract, store
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    monkeypatch.setattr(consent, "_overrides_path", lambda: tmp_path / "consent.json")
    consent._reset_for_tests()
    monkeypatch.setattr(playbook, "checkpoint_one", lambda rec: "")
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    from widgets.mensajeria.actions import replies

    def target(p, **kw):
        who = p.get("contact") or "self"
        return {"ok": True, "name": who, "platform": p.get("platform") or "whatsapp", "to": who, "chatId": who}

    monkeypatch.setattr(replies._d._outbound, "resolve_target", target)
    untrusted.reset()
    his_words.reset()

    def rec(uid, goal):
        ts.task_put({"id": uid, "title": goal[:60], "goal": goal, "state": "running", "created_at": int(time.time())})
        ts.task_patch(uid, playbook="message")
        return SimpleNamespace(task_id=uid, playbook_chosen="message", uid=uid, started=time.time(), depth=0,
                               trace_id="", surface="", sheet="", mandate={}, reading=None, heard=[goal], own_words=True)
    yield SimpleNamespace(rec=rec)
    consent._reset_for_tests()
    memdb.reset_db()


# ── the exit door ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_group_with_people_he_named_asks_once_with_its_own_question(world, monkeypatch):
    """02:05:47, 02:07:13, 02:07:46 — three questions for one group, all of them the MESSAGE's. Since 2026-11-22 the
    type is sensitive (it puts the people he named in it: same threshold as changing who is in one), so the worker's
    exit door asks ONCE, with the group's own question, never the message's."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    assert voc.of("messaging.create_group").level == "sensitive" and voc.asks_by_itself("messaging.create_group")
    assert exit_gate.leaves("mensajeria", "create_group"), "it still leaves: it crosses the door and is followed"
    ex = exit_gate.leave(world.rec("g-1", "create a WhatsApp group with Odile called Shopping list"), "widget_data", CALL)
    assert ex.verdict == "ask" and not ex.refused, ex
    assert ex.event == "messaging.create_group@whatsapp" and "Shopping list" in ex.question
    assert ex.question != exit_gate.ready_question("mensajeria", "send_to", {"contact": "Odile Varga"}), \
        "never the message's sentence for a group"
    # disarmed: a type nobody declared asks too — the rule reads the declaration, never the act's name
    assert voc.asks_by_itself("messaging.send_new") and voc.asks_by_itself("nothing.declared")


def test_a_group_born_with_a_first_message_is_a_send_and_asks_its_own_question_once(world, monkeypatch):
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    with_text = {**CALL, "payload": {**GROUP, "text": "we are out of milk"}}
    ex = exit_gate.leave(world.rec("g-2", "create a group with Odile called Shopping list and tell them hi"),
                         "widget_data", with_text)
    assert ex.verdict == "ask" and ex.event == "messaging.send_new@whatsapp", ex
    assert "Shopping list" in ex.question and "Odile Varga" in ex.question and "we are out of milk" in ex.question
    assert ex.question != exit_gate.ready_question("mensajeria", "send_to", {"contact": "Odile Varga"}), \
        "never the message's sentence for a group"
    assert exit_risk.family("mensajeria", "create_group", with_text["payload"]) == "act", "and it is told as a group"


def test_the_worker_is_told_the_acts_own_steps_and_fields(monkeypatch):
    """02:07:39 — a worker read the whole card (30 KB) and searched it to learn how a group is created. The brief of an
    act that is not a message carries that act's declaration; a message never reaches a worker (V2-938)."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    brief = send_errand.brief_block({"playbook": "message", "send": {"widget": "mensajeria", "action": "create_group",
                                                                    "payload": {}}})
    assert "mensajeria:create_group" in brief and "members" in brief and "platform" in brief
    assert "widget data mensajeria create_group" in brief and "draft" not in brief
    msg = send_errand.brief_block({"playbook": "message", "send": {"widget": "mensajeria", "action": "send_to", "payload": {}}})
    assert "create_group" not in msg


# ── an act that landed is final ─────────────────────────────────────────────────────────────────────────────────
def test_a_request_whose_act_already_landed_never_asks_about_it_again(world):
    """01:23 → 02:04 — a message already sent kept «shall I send it?» open on its row, and his next order fell into
    it. Once the receipt of an act is in, the same act of the same request is refused at the door: no question, no
    second run."""
    send = {"widget_id": "mensajeria", "action": "send_to", "payload": {"contact": "Odile Varga", "text": "good night"}}
    rec = world.rec("z-1", "tell Odile good night")
    assert exit_gate.leave(rec, "widget_data", send).verdict == "ask"
    send_receipt._mark_landed("z-1", "mensajeria", "send_to", {**send["payload"], "playbook": "message"})
    again = exit_gate.leave(rec, "widget_data", send)
    assert again.verdict == "refused" and "ALREADY DONE" in again.refused and not again.question
    other = {**send, "payload": {"contact": "Odile Varga", "text": "see you tomorrow"}}
    assert exit_gate.leave(rec, "widget_data", other).verdict == "ask", "other words are another act"
    assert exit_gate.leave(world.rec("z-2", "tell Odile good night"), "widget_data", send).verdict == "ask", \
        "another request is asked: only the request that sent it is done with it"


# ── the confirmation is a step with an order: his rule, his words on the task, else one question ───────────────
SEND = {"widget_id": "mensajeria", "action": "send_to", "payload": {"contact": "Odile Varga", "text": "good night"}}


@pytest.mark.parametrize("rule, verdict", [("allow", "released"), ("never", "refused"), ("ask", "ask"), ("", "ask")])
def test_his_rule_for_the_type_decides_before_the_declared_risk(world, rule, verdict):
    """«WhatsApps, without asking»: a rule HE wrote for the type lets it leave with no question (`never` refuses it);
    the factory's own `allow` for a message is not his and still asks. Disarm: `asks_by_itself` reads the declared
    risk first → his `allow` still asks → red."""
    import rules
    rules._reset_for_tests()
    if rule:
        rules.add(rules.class_scope("messaging.send_new"), "gate", "consent", rule, text="his rule for messages")
    try:
        ex = exit_gate.leave(world.rec("z-3", "tell Odile good night"), "widget_data", SEND)
        assert ex.verdict == verdict, (ex.verdict, ex.question, ex.refused)
    finally:
        rules._reset_for_tests()


def review_call(rec, call, *, note=None, decision="waive"):
    from nucleo.workers import exit_review, task_record
    source = note or exit_review.initial(ts.task_get(rec.uid))
    return task_record.review(rec, {**source, "scope": "act", "decision": decision,
                                    "act": {"action": "widget_data", "payload": call}})


def test_a_sentence_of_his_on_the_task_confirms_it_and_one_that_is_not_his_asks(world):
    """A citation proves origin only. The worker must also bind its decision to the exact outgoing call."""
    from nucleo.circuit import ask_trace
    from nucleo.workers import task_record
    rec = world.rec("z-4", "tell Odile good night")
    ts.task_patch("z-4", progress={"card": {"operator_iv": "test-turn", "heard": "Tell Odile good night, and send it without asking me."}})
    cite = lambda words: {**SEND, "payload": {**SEND["payload"], "confirmed_by": words}}   # noqa: E731
    assert exit_gate.leave(rec, "widget_data", cite("SEND IT without asking me")).verdict == "ask"
    assert review_call(rec, cite("SEND IT without asking me"))["ok"]
    ex = exit_gate.leave(rec, "widget_data", cite("SEND IT without asking me"))
    assert ex.verdict == "released" and ex.review["decision"] == "waive"
    assert "confirmed_by" not in ex.payload["payload"], "the door's own field never reaches the card"
    made_up = exit_gate.leave(rec, "widget_data", cite("yes, go ahead and send it"))
    assert made_up.verdict == "ask" and "confirmed_by" not in made_up.payload["payload"]
    assert exit_gate.leave(rec, "widget_data", cite("it without")).verdict == "ask", "another fragment has no grant"
    assert exit_gate.leave(rec, "widget_data", cite("end it")).verdict == "ask", "never a piece of a word"
    note = task_record.said("z-4", "ok, let it go now")
    assert review_call(rec, cite("let it go now"), note=note)["ok"]
    ask_trace.keep_answer({"uid": "z-4"}, "venga, mándalo")
    assert exit_gate.leave(rec, "widget_data", cite("let it go now")).verdict == "released"
    assert exit_risk.his_own_words(rec.uid, "Venga, mandalo")
    assert exit_gate.leave(rec, "widget_data", cite("Venga, mandalo")).verdict == "ask"
    other = world.rec("z-5", "tell Odile good night")
    assert exit_gate.leave(other, "widget_data", cite("venga, mándalo")).verdict == "ask", "another task's words are not this one's"


@pytest.mark.parametrize("cls", ["payment.authorize", "errand.account_change"])
def test_an_act_of_the_level_that_always_asks_is_never_confirmed_by_a_cited_sentence(world, monkeypatch, cls):
    """INI-083 #528/#546: for an act at the level that asks even with a clear order (money, his account), no sentence
    the worker cites is his yes — not even his own words on this row. The door asks ITS question, holding the act; his
    yes to that question runs that act once (`worker_api_answer`). Disarm: the cited path back for it → released."""
    from nucleo.circuit import ask_trace
    rec = world.rec("z-6", "tell Odile good night")
    ts.task_patch("z-6", progress={"card": {"operator_iv": "test-turn", "heard": "Tell Odile good night, and send it without asking me."}})
    ask_trace.keep_answer({"uid": "z-6"}, "venga, mándalo")
    assert review_call(rec, {**SEND, "payload": {**SEND["payload"], "confirmed_by": "send it without asking me"}})["ok"]
    monkeypatch.setattr(exit_gate, "klass", lambda wid, act, inner: cls)
    for words in ("send it without asking me", "venga, mándalo"):
        ex = exit_gate.leave(rec, "widget_data", {**SEND, "payload": {**SEND["payload"], "confirmed_by": words}})
        assert ex.verdict == "ask" and ex.question, (cls, words, ex.verdict)


def test_the_cited_sentence_reaches_the_door_from_the_workers_command(monkeypatch):
    """The worker writes `confirmed_by='…'` beside the act's fields; the command takes it though the card declares no
    such field, and the door reads it off the call. Disarm: the command checks declared fields only → refused → red."""
    from nucleo import on_his_behalf as ob
    from nucleo.cli import widget as cli
    sent = []
    monkeypatch.setattr(cli, "_act", lambda action, payload: sent.append(payload) or {"ok": True, "result": {}})
    cli.main(["widget", "data", "mensajeria", "send_to", "contact=Odile Varga", "text=good night",
              "confirmed_by=and send it without asking me"])
    assert sent and ob._resolve(sent[0])[2] == {"contact": "Odile Varga", "text": "good night",
                                                exit_risk.CONFIRMED_BY: "and send it without asking me"}, sent
    cli.main(["widget", "data", "mensajeria", "send_to", "contact=Odile Varga", "nonsense=1"])
    assert len(sent) == 1, "a field nobody declared is still refused"


def test_two_drafts_to_one_chat_in_one_task_are_two_acts(world):
    """`send_draft` carries no text of its own: its identity takes the text its card will send, read before the act.
    A second draft to the same person is asked about, never refused as already done. Disarm: the identity is the call
    alone → the second draft is «ALREADY DONE» → red."""
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    cd.apply_action("add_contact", {"name": "Odile Varga", "phone": "611 204 377"})
    call = {"contact": "Odile Varga"}
    assert md.apply_action("draft", {**call, "text": "good night", "channel": "whatsapp"})["ok"]
    first = send_receipt._terms("mensajeria", "send_draft", call)
    send_receipt._mark_landed("z-9", "mensajeria", "send_draft", call, first)       # it went: the draft is gone
    md.apply_action("discard_draft", call)
    assert md.apply_action("draft", {**call, "text": "see you tomorrow", "channel": "whatsapp"})["ok"]
    assert send_receipt._terms("mensajeria", "send_draft", call) != first
    assert not send_receipt.landed("z-9", "mensajeria", "send_draft", call), "another text is another act"
    md.apply_action("discard_draft", call)
    assert md.apply_action("draft", {**call, "text": "good night", "channel": "whatsapp"})["ok"]
    assert send_receipt.landed("z-9", "mensajeria", "send_draft", call), "the very same text again is the act that landed"


def test_the_real_card_takes_its_draft_back(tmp_path, monkeypatch):
    from widgets import effects, store
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    cd.apply_action("add_contact", {"name": "Odile Varga", "phone": "611 204 377"})
    assert md.apply_action("draft", {"contact": "Odile Varga", "text": "good night", "channel": "whatsapp"})["ok"]
    assert not md.apply_action("draft", {"contact": "Odile Varga", "text": "", "channel": "whatsapp"}).get("ok"), \
        "disarmed: an empty text is not how a draft is taken back"
    undo = effects._manifest("mensajeria")["actions"]["send_draft"]["taken_back_by"]   # on the act his no refuses
    assert md.apply_action(undo, {"contact": "Odile Varga"})["ok"] and not (md.load_db().get("drafts") or {})


def test_his_no_takes_back_the_draft_the_refused_send_would_have_sent_once(world, monkeypatch):
    """The act his question RETAINED names what is taken back (`taken_back_by` on that act, the fields both share):
    his no to «send the draft to her» discards that draft — and only once, so a second no never reaches another draft
    of his. Disarm: `withdraw` no longer marks the entry → the second call discards the other draft → red."""
    from nucleo.circuit import asker
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    cd.apply_action("add_contact", {"name": "Odile Varga", "phone": "611 204 377"})
    cd.apply_action("add_contact", {"name": "Wren Abara", "phone": "600 000 002"})
    for who in ("Wren Abara", "Odile Varga"):
        assert md.apply_action("draft", {"contact": who, "text": "good night", "channel": "whatsapp"})["ok"]
    world.rec("z-7", "tell Odile good night")
    held = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_draft",
                                                 "payload": {"contact": "Odile Varga"}}}
    asker.keep("z-7", {"ask_id": "q-7", "question": "Shall I send it?", "state": "answered", "retained": held})
    assert send_errand.withdraw("z-7") is True
    left = [str((d.get("target") or {}).get("name") or "") for d in (md.load_db().get("drafts") or {}).values()]
    assert left == ["Wren Abara"], left
    assert send_errand.withdraw("z-7") is False and len(md.load_db().get("drafts") or {}) == 1
    asker.keep("z-8", {"ask_id": "q-8", "retained": {"action": "widget_data", "payload": {
        "widget_id": "mensajeria", "action": "send_to", "payload": {"contact": "Wren Abara", "text": "hello"}}}})
    assert send_errand.withdraw("z-8") is False, "an act that declares nothing to take back takes nothing back"


def test_an_undo_that_fails_is_not_marked_taken_back(world, monkeypatch):
    """Taking back is done only when the card's act SAID ok: an undo that raised, or answered not ok, returns False and
    leaves the entry owed, so it is never told as done. Disarm: mark before reading the answer → red."""
    from nucleo.circuit import asker
    from widgets import hooks
    held = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_draft",
                                                 "payload": {"contact": "Odile Varga"}}}
    for uid, answer in (("z-9", hooks.NONE), ("z-10", {"ok": False, "error": "no draft"})):
        world.rec(uid, "tell Odile good night")
        asker.keep(uid, {"ask_id": f"q-{uid}", "question": "Shall I send it?", "state": "answered", "retained": held})
        monkeypatch.setattr(hooks, "call", lambda *a, _r=answer, **k: _r)
        assert send_errand.withdraw(uid) is False
        assert not asker.artefact(uid).get("taken_back"), uid


# ── the order's own name travels the REAL route: accepted → queued to the owner → its outbox row ────────────────
@pytest.mark.parametrize("action, call", [("send_to", {"contact": "Odile Varga", "text": "good night", "channel": "whatsapp"}),
                                          ("send_draft", {"contact": "Odile Varga"}),
                                          ("create_group", {"platform": "whatsapp", "name": "Trip", "members": ["Odile Varga"]})])
def test_the_ref_the_caller_is_given_is_the_ref_of_the_order_the_owner_queues(world, monkeypatch, action, call):
    """Measured live (2026-11-25): by the backed route the answer is computed read-only and the mutation is queued to
    the card's owner, which named the order afterwards — the caller's answer carried no `ref`, the receipt fell back to
    the clause by his name for her, and a sent message was told «not confirmed yet». The order is named when it is
    accepted; the owner queues it under that name, which travels in the route's OWN field: a `ref` in the payload is
    the card's composer's Send, and a worker's send is never read as that. Disarm: the route queues the payload as it
    came → the owner mints another `ref` → red."""
    import asyncio
    from nucleo.circuit import verify
    from widgets import server_api, supervisor
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    cd.apply_action("add_contact", {"name": "Odile Varga", "phone": "611 204 377"})
    if action == "send_draft":
        assert md.apply_action("draft", {**call, "text": "good night", "channel": "whatsapp"})["ok"]
    queued = []
    monkeypatch.setattr(supervisor, "is_backed", lambda wid: wid == "mensajeria")
    monkeypatch.setattr(supervisor, "enqueue", lambda wid, act, payload: queued.append((act, dict(payload))) or True)
    from connectors import exit as lanes
    call = lanes.by(lanes.WORKER, dict(call))                             # stamped by the exit door, as a worker's act is
    result = asyncio.run(server_api.brain_action("mensajeria", action, dict(call)))
    assert result.get("ok") and result.get("queued"), result
    ref = send_receipt._ref_of({"ok": True, "result": {"widget": "mensajeria", "action": action, "data": result}})
    from widgets.contract import ORDER_REF
    from widgets.mensajeria import card_send
    assert ref and queued and queued[0][1].get(ORDER_REF) == ref and "ref" not in queued[0][1], (ref, queued)
    assert not card_send.is_card_send(queued[0][1]), "a worker's send is never the card's own Send"
    assert ORDER_REF not in call, "the name is added only as the order is queued: never part of the act's identity"
    owner = md.apply_action(*queued[0])                                  # the owner drains its mailbox
    assert not (isinstance(owner, dict) and owner.get("ok") is False), owner
    rows = [r for r in (md.load_db().get("outbox") or []) if r.get("ref") == ref]
    assert len(rows) == 1, (ref, md.load_db().get("outbox"))
    monkeypatch.setattr(verify, "card_view", lambda wid: md.view_data())
    assert send_receipt.receipt("mensajeria", ref, None) == ("", ""), "queued: no receipt yet"
    from widgets.messages import sent
    db = md.load_db()
    assert sent.outbox_settle(db, ref, True)
    md.store.save(md.WIDGET_ID, db)
    his_way = send_receipt.end_state("mensajeria", action, {"contact": "Odille Vargas", "name": "Tripp"})   # his spelling
    assert send_receipt.receipt("mensajeria", ref, his_way) == ("sent", ""), "its own row says it, whatever the name"


def _hold(uid, entry):
    """Seed the retained decision through the generation's writer, even for an empty answer."""
    from nucleo.circuit import answer_claim, asker
    aid = entry["ask_id"]
    assert asker.ask(uid, {"ask_id": aid, "retained": entry["retained"], "question": "Send?"}) == aid
    if entry["state"] == "pending":
        return
    won, held = answer_claim.claim(uid, aid, channel="screen")
    by = answer_claim.holder(held)
    assert won
    if not entry.get("declined"):
        assert not answer_claim.start(uid, aid, by=by)
    finish = answer_claim.UNKNOWN if (entry.get("result") or {}).get("outcome") == "unknown" else answer_claim.DONE
    assert asker.keep(uid, {**asker.artefact(uid), **entry}, by=by, finish=finish)


@pytest.mark.parametrize("decision, verdict", [
    ({"declined": True}, "refused"),
    ({"result": {"ok": False, "undecided": True}}, "ask"),
    ({"result": {"ok": False, "changes": True}}, "ask"),
    ({"state": "pending"}, "ask"),
    ({"result": {"ok": False, "outcome": "unknown"}}, "refused"),
])
def test_a_prior_waiver_cannot_override_a_later_hold(world, decision, verdict):
    rec = world.rec("held", "tell Odile good night")
    waiver = "send without asking"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    cited = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert review_call(rec, cited)["ok"]
    assert exit_gate.leave(rec, "widget_data", cited).verdict == "released"
    _hold(rec.uid, {"uid": rec.uid, "ask_id": "held-question", "state": "answered",
                         "retained": {"action": "widget_data", "payload": SEND}, **decision})
    assert exit_gate.leave(rec, "widget_data", cited).verdict == verdict
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == verdict


@pytest.mark.parametrize("decision", [
    {"declined": True},
    {"result": {"ok": False, "error": "not run"}},
    {"result": {"ok": False, "outcome": "unknown"}},
    {"result": {"ok": True}},
])
def test_retained_exit_follows_its_declared_act_across_questions(world, decision):
    from nucleo.circuit import asker

    rec = world.rec("history", "deliver both messages")
    waiver = "send without asking"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    same = {**SEND, "payload": {**SEND["payload"], "text": "GOOD NIGHT", "extra": 1, "confirmed_by": waiver}}
    other = {**same, "payload": {**same["payload"], "text": "good morning"}}
    assert review_call(rec, other)["ok"]
    _hold(rec.uid, {"ask_id": "first", "state": "answered", "answer": "reply",
                         "retained": {"action": "widget_data", "payload": SEND}, **decision})
    assert exit_gate.leave(rec, "widget_data", same).verdict == "refused"
    assert exit_gate.leave(rec, "widget_data", other).verdict == "released"
    assert asker.ask(rec.uid, {"ask_id": "second", "state": "pending", "question": "Which list?"}) == "second"
    assert exit_gate.leave(rec, "widget_data", same).verdict == "refused"
    assert exit_gate.leave(rec, "widget_data", other).verdict == "released"
    assert "good night" not in str(asker.answered(rec.uid))


@pytest.mark.parametrize("waiver,fragment", [("send without asking", "wait, I was"),
                                             ("mándalo sin preguntar", "espera, que iba a")])
def test_incomplete_answer_resumes_without_releasing_the_retained_exit(world, monkeypatch, waiver, fragment):
    import asyncio
    from unittest.mock import AsyncMock, Mock

    from nucleo.circuit import asker
    from nucleo.acts import errand
    from nucleo.cli import worker_api

    rec = world.rec("resume", waiver)
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    cited = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    dispatch, resume = AsyncMock(), Mock(return_value=1)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(errand, "escalate_to_slowbrain", resume)
    ask_id = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    assert asyncio.run(worker_api.answer(ask_id, fragment, addressed=True))
    resume.assert_called_once()
    assert "did NOT run" in resume.call_args.kwargs["context"]["resume"]["rebrief"]
    assert asker.artefact(rec.uid)["result"]["undecided"]
    worker_api._register_ask(rec, "Which list?")
    worker_api._ACTS.clear()
    assert exit_gate.leave(rec, "widget_data", cited).verdict == "ask"
    assert asker.artefact(rec.uid)["question"] == "Which list?"
    dispatch.assert_not_called()


def test_a_legacy_retained_exit_is_classified_before_another_question_replaces_it(world):
    from nucleo.circuit import asker

    rec = world.rec("legacy", "send without asking")
    ts.artifact_put(rec.uid, asker.ASK_SLOT, {"ask_id": "old", "state": "answered", "answer": "yes",
                    "retained": {"action": "widget_data", "payload": SEND}, "result": {"ok": False, "error": "not run"}})
    ts.artifact_put(rec.uid, asker.ANSWERED_SLOT, {"old": {"question": "Send?", "answer": "yes"}})
    asker.ask(rec.uid, {"ask_id": "new", "question": "Which list?"})
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"


def test_a_current_yes_runs_the_retained_exit_once(world, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    from nucleo.circuit import asker
    from nucleo.cli import worker_api

    rec = world.rec("yes", "send the message")
    dispatch = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *a: None)
    monkeypatch.setattr(send_receipt, "record_end_state", lambda *a, **k: None)
    monkeypatch.setattr("nucleo.request.errand_end.resumes_on_receipt", lambda *a: None)
    ask_id = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    assert asyncio.run(worker_api.answer(ask_id, "Yes", choice=0, resume=False))
    dispatch.assert_awaited_once()
    assert asker.artefact(rec.uid)["result"]["ok"]
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"


def test_an_empty_button_decline_survives_the_next_question(world, monkeypatch):
    import asyncio
    from nucleo.circuit import asker
    from nucleo.cli import worker_api

    rec = world.rec("button", "compare offers and share the list")
    ts.task_patch(rec.uid, playbook="errand")  # the remaining goal can ask another question
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask_id = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    assert asyncio.run(worker_api.answer(ask_id, "", choice=1, resume=False))
    assert asker.artefact(rec.uid)["declined"]
    assert asker.ask(rec.uid, {"ask_id": "next", "state": "pending", "question": "Which list?"}) == "next"
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"
    assert asker.answered(rec.uid)[ask_id]["declined"]


def test_an_approved_exit_without_a_receipt_cannot_be_taken_again(world):
    from nucleo.circuit import asker, waits

    rec = world.rec("running", "send without asking")
    from nucleo.circuit import answer_claim
    entry = {"ask_id": "running", "question": "Send?", "retained": {"action": "widget_data", "payload": SEND}}
    assert asker.ask(rec.uid, entry) == "running"
    won, held = answer_claim.claim(rec.uid, "running", channel="screen")
    by = answer_claim.holder(held)
    assert won and not answer_claim.start(rec.uid, "running", by=by)
    assert asker.keep(rec.uid, {**asker.artefact(rec.uid), "state": waits.APPROVED, "answer": "Yes"}, by=by)
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"
    assert exit_gate.leave(rec, "widget_data", SEND, answering="running").verdict == "refused"


@pytest.mark.parametrize("extra", [[], [{"contact": "Someone else", "text": "Good morning"}]])
@pytest.mark.parametrize("shared", ["", "text", "contact", "to_self"])
def test_batch_retained_exit_cannot_hide_a_declined_part(world, extra, shared, monkeypatch):
    from widgets.mensajeria.actions import replies

    waiver = "send without asking"
    rec = world.rec("batch", waiver)
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    send = {**SEND, "payload": {"to_self": True, "text": "good night"}} if shared == "to_self" else SEND
    first = dict(send["payload"])
    defaults = {shared: first.pop(shared)} if shared else {}
    batch = {**SEND, "payload": {**defaults, "sends": [first, *extra], "confirmed_by": waiver}}
    parts, error = replies.send_parts(batch["payload"])
    assert not error and parts[0][1] == {**send["payload"], "confirmed_by": waiver}
    assert review_call(rec, batch)["ok"]
    assert exit_gate.leave(rec, "widget_data", batch).verdict == "released"
    _hold(rec.uid, {"ask_id": "one", "state": "answered", "answer": "No", "declined": True,
                         "retained": {"action": "widget_data", "payload": send}})
    assert exit_gate.leave(rec, "widget_data", batch).verdict == "refused"


@pytest.mark.parametrize("playbook,call,multiple", [
    ("message", SEND, False), ("errand", SEND, False), ("errand", CALL, False), ("message", SEND, "multiple"),
    ("message", SEND, "action"), ("message", SEND, "recipient"),
], ids=["send", "auxiliary", "payment", "two-recipients", "other-action", "other-recipient"])
def test_refusal_scope_follows_the_goal_of_this_row(world, monkeypatch, playbook, call, multiple):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from nucleo import circuit
    from nucleo.circuit import asker
    from nucleo.cli import worker_api, worker_api_resume

    rec = world.rec("scope", "Send the offer" if playbook == "message" else "Compare guitars")
    rec.playbook_chosen = playbook
    ts.task_patch(rec.uid, playbook=playbook)
    from nucleo.circuit import spec
    goal = {"widget": "results", "collection": "items"}
    identity = {}
    question = "Send the offer?"
    if call is CALL:
        monkeypatch.setattr(exit_gate, "klass", lambda *a: "payment.authorize")
        offer = exit_gate.leave(rec, "widget_data", call)
        assert offer.verdict == "ask"
        question = offer.question
    if playbook == "message":
        goal = {"widget": "mensajeria", "collection": "sent", "where": {"name": "Odile Varga"}}
        identity["action"] = "reply" if multiple == "action" else "send_to"
        payload = {**SEND["payload"], "contact": "Someone else"} if multiple == "recipient" else SEND["payload"]
        if multiple != "action":
            identity["act"] = exit_risk.act_identity("mensajeria", "send_to", payload)
        if multiple == "multiple":
            goal = {"all": [goal, {**goal, "where": {"name": "Someone else"}}]}
    ts.artifact_put(rec.uid, spec.ARTIFACT_SLOT, {"done_when": goal, **identity})
    rec.done_when = goal
    resume, dispatch = Mock(), AsyncMock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask = worker_api._register_ask(rec, question, retained={"action": "widget_data", "payload": call})
    assert asyncio.run(worker_api.answer(ask, "No", choice=1))
    rec.parked = False  # the resumed worker is no longer waiting on the question
    assert asker.answered(rec.uid)[ask]["declined"]
    assert exit_gate.leave(rec, "widget_data", call).verdict == "refused"
    assert exit_gate.leave(world.rec("independent", "Send the offer"), "widget_data", call).verdict != "refused"
    dispatch.assert_not_called()
    if playbook == "message" and not multiple:
        assert ts.task_get(rec.uid)["state"] == "cancelled"
        resume.assert_not_called()
        assert circuit._close(rec, 3) == "skipped"
        return
    assert ts.task_get(rec.uid)["state"] not in ts.DONE_STATES
    resume.assert_called_once_with(rec.uid, asker.artefact(rec.uid))
    other = {**SEND, "payload": {**SEND["payload"], "text": "Which model?"}}
    assert exit_gate.leave(rec, "widget_data", other).verdict != "refused"
    check = Mock(return_value=("unmet", ""))
    monkeypatch.setattr(circuit, "verdict_of", check)
    rec.result_summary, rec.goal, rec.kind = "", "Compare guitars", "generic"
    circuit._close(rec, 3)
    check.assert_called_once_with(rec)


def test_refusal_scope_lost_write_never_consumes_an_old_decision(world, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from nucleo import circuit
    from nucleo.cli import worker_api, worker_api_resume

    rec = world.rec("lost", "Send the offer")
    resume, dispatch = Mock(), AsyncMock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    ts.artifact_put(rec.uid, circuit.DECLINED_SLOT, {"action": "send_to", "send": True})
    move = ts.artifact_move

    def lose_veto(*args, **kwargs):
        archive = kwargs.get("archive")
        if archive and archive[0] == circuit.DECLINED_SLOT:
            return None
        return move(*args, **kwargs)

    monkeypatch.setattr(ts, "artifact_move", lose_veto)
    assert not asyncio.run(worker_api.answer(ask, "No", choice=1))
    assert ts.task_get(rec.uid)["state"] == "waiting"
    resume.assert_not_called()
    dispatch.assert_not_called()


@pytest.mark.parametrize("clause,ends", [
    ({"where": {"name": "Odile Varga"}}, True),
    ({"where": {"name~": "Odile"}}, False),
    ({"where": {"name~": "ODILE VARGA"}}, True),
    ({"where": {"name": "Someone else"}}, False),
    ({"where": {"body~": "good night", "queued": "false"}}, False),
    ({"where": {"name": "Odile Varga"}, "with": {"body": "good night"}}, True),
    ({"where": {"name": "Odile Varga"}, "with": {"message": "GOOD NIGHT"}}, True),
    ({"where": {"name": "Odile Varga"}, "with": {"body": "good morning"}}, False),
    ({"where": {"name": "Odile Varga"}, "with": {"body": "night"}}, False),
    ({"where": {"name": "Odile Varga"}, "with": {"body": "Odile Varga"}}, False),
    ({"where": {"name": "Odile Varga"}, "with": {"body": "good night"}, "acted": "report.message_id"}, False),
    ({"where": {"name": "Odile Varga"}, "acted": "report.message_id"}, False),
], ids=["sole", "contained", "sole-folded", "other-recipient", "reply", "same_body", "body_alias",
        "different_body", "partial_body", "recipient_as_body", "body_and_acted", "acted_row"])
def test_goal_before_dispatch_uses_the_declared_conditions(world, monkeypatch, clause, ends):
    import asyncio
    from unittest.mock import Mock
    from nucleo.circuit import spec
    from nucleo.cli import worker_api, worker_api_resume

    rec = world.rec("born", "Deliver the message")
    rec.done_when = {"widget": "mensajeria", "collection": "sent", **clause}
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    spec.born(rec)
    entry = spec.of_task(rec.uid)
    assert entry and not entry.get("action") and not entry.get("act")
    assert entry["done_when"]["all"][0] == rec.done_when["all"][0] == {"widget": "mensajeria", "collection": "sent", **clause}
    resume = Mock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    assert asyncio.run(worker_api.answer(ask, "No", choice=1))
    assert (ts.task_get(rec.uid)["state"] == "cancelled") is ends
    assert resume.call_count == int(not ends)
    assert spec.withdrawn(rec.uid) is ends


def _lose_answer_history(monkeypatch):
    from nucleo.circuit import asker
    move = ts.artifact_move

    def fail(*args, **kwargs):
        archive = kwargs.get("archive")
        if archive and archive[0] == asker.ANSWERED_SLOT:
            return None
        return move(*args, **kwargs)

    monkeypatch.setattr(ts, "artifact_move", fail)


def test_refusal_history_loss_stops_resume_and_preserves_the_veto(world, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from nucleo import circuit
    from nucleo.circuit import asker
    from nucleo.cli import worker_api, worker_api_resume

    waiver = "send without asking"
    rec = world.rec("partial", waiver)
    ts.task_patch(rec.uid, playbook="errand", progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    resume, dispatch = Mock(), AsyncMock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    _lose_answer_history(monkeypatch)
    asyncio.run(worker_api.answer(ask, "", choice=1))
    assert circuit.declined(rec.uid) and not asker.answered(rec.uid)
    asker.ask(rec.uid, {"ask_id": "next", "question": "Which list?", "state": "pending"})
    assert asker.artefact(rec.uid)["ask_id"] == "next"
    cited = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    assert exit_gate.leave(rec, "widget_data", cited).verdict == "refused"
    other = {**cited, "payload": {**cited["payload"], "text": "good morning"}}
    assert review_call(rec, other)["ok"]
    assert exit_gate.leave(rec, "widget_data", other).verdict == "released"
    assert ts.task_get(rec.uid)["state"] not in ts.DONE_STATES
    resume.assert_not_called()
    dispatch.assert_not_called()


def test_refusal_history_loss_leaves_the_same_no_retryable(world, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from nucleo.circuit import asker
    from nucleo.cli import worker_api, worker_api_resume

    rec = world.rec("retry", "Send the message")
    resume, dispatch = Mock(), AsyncMock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    monkeypatch.setattr(worker_api, "_exec_allow", dispatch)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    with monkeypatch.context() as lost:
        _lose_answer_history(lost)
        assert not asyncio.run(worker_api.answer(ask, "", choice=1))
        assert ts.task_get(rec.uid)["state"] == "waiting"
        assert worker_api._ACTS[ask]["state"] == asker.artefact(rec.uid)["state"] == "pending"
        assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"
        resume.assert_not_called()
    worker_api._ACTS.clear()  # retry from the row, with no in-process answer
    assert not asyncio.run(worker_api.answer(ask, "Yes", choice=0))
    assert asyncio.run(worker_api.answer(ask, "", choice=1))
    assert ts.task_get(rec.uid)["state"] == "cancelled"
    assert asker.answered(rec.uid)[ask]["declined"]
    assert asker.artefact(rec.uid)["state"] == "answered"
    resume.assert_not_called()
    dispatch.assert_not_called()


@pytest.mark.parametrize("legacy", [False, True])
def test_answer_history_survives_a_missing_or_stale_snapshot(world, monkeypatch, legacy):
    import asyncio
    from nucleo.circuit import asker
    from nucleo.cli import worker_api
    from nucleo.request.consent_ask import act_terms

    rec = world.rec("history-write", "compare offers")
    ts.task_patch(rec.uid, playbook="errand")
    prior = {"terms": act_terms("mensajeria", "send_to", SEND["payload"]), "outcome": "declined"}
    other = {**SEND, "payload": {**SEND["payload"], "text": "another offer"}}
    held = {"action": "widget_data", "payload": other}
    seen = {"q": {"question": "Send?", "answer": "No", "at": 1}} if legacy else {}
    ts.artifact_put(rec.uid, asker.ANSWERED_SLOT, {**seen, "earlier": prior})
    with monkeypatch.context() as stale:
        stale.setattr(asker, "answered", lambda uid: dict(seen))
        if legacy:
            ts.artifact_put(rec.uid, asker.ASK_SLOT, {"ask_id": "q", "state": "answered", "retained": held,
                                                      "declined": True, "answer": "No"})
            assert asker.ask(rec.uid, {"ask_id": "next", "question": "Which list?"})
        else:
            assert asker.ask(rec.uid, {"ask_id": "q", "question": "Send?", "retained": held})
            taken = asyncio.run(worker_api.answer("q", "", choice=1, resume=False))
    history = asker.answered(rec.uid)
    assert history.get("earlier") == prior
    assert history["q"]["outcome"] == "declined"
    assert exit_gate.leave(rec, "widget_data", SEND).verdict == "refused"
    if legacy:
        assert history["q"]["at"] == 1
    else:
        assert taken


@pytest.mark.parametrize("result", [{"ok": True}, {"ok": False, "outcome": "unknown"}])
def test_displaced_dispatch_still_guards_its_own_exit(world, monkeypatch, result):
    import asyncio
    from nucleo.circuit import asker
    from nucleo.cli import worker_api, worker_api_answer as wa

    rec = world.rec("late", "deliver both messages")
    waiver = "send without asking"
    ts.task_patch(rec.uid, progress={"card": {"operator_iv": "test-turn", "heard": waiver}})
    same = {**SEND, "payload": {**SEND["payload"], "confirmed_by": waiver}}
    other = {**same, "payload": {**same["payload"], "text": "good morning"}}
    assert review_call(rec, other)["ok"]
    ask = worker_api._register_ask(rec, "Send?", retained={"action": "widget_data", "payload": SEND})
    during = []

    async def dispatch(*args):
        asker.ask(rec.uid, {"ask_id": "next", "question": "Which list?"})
        during.append(exit_gate.leave(rec, "widget_data", same).verdict)
        return result

    monkeypatch.setattr(wa, "_run_retained", dispatch)
    asyncio.run(wa.answer(ask, "Yes", choice=0, resume=False))
    assert asker.artefact(rec.uid)["ask_id"] == "next"
    assert exit_gate.leave(rec, "widget_data", same).verdict == "refused"
    assert during == ["refused"]
    assert exit_gate.leave(rec, "widget_data", other).verdict == "released"


def test_only_composed_fields_get_a_content_review(monkeypatch):
    from nucleo.workers.prompts import catalog, first_act
    from widgets import effects
    rule = catalog.words("content_review")
    from nucleo.workers.prompts import playbook
    unnamed = {"errand_class": {"choice": "sends_for_him", "confidence": 1.0}}
    assert rule and playbook.block(playbook.ERRAND, "", task_context=unnamed) == playbook.block(playbook.ERRAND, "")
    assert rule not in playbook.block(playbook.ERRAND, "")
    for wid, act in (("mensajeria", "send_to"), ("mensajeria", "reply"), ("agenda", "invite")):
        method = send_errand._act_steps(wid, act)
        assert method.count(rule) == 1 and method.index(rule) < method.index("confirmed_by")
    assert rule not in send_errand._act_steps("mensajeria", "unsend")
    assert rule in first_act.act_block({}, {"heard": "continue", "first_act": {"widget": "documento", "action": "append"}})
    action = {"payload": {"prose": "string"}, "slots": {"body": {"key": "prose", "from": "composed"}}}
    monkeypatch.setattr(effects, "_manifest", lambda wid: {"actions": {"publish": action}})
    assert rule in send_errand._act_steps("custom", "publish")
    action["slots"]["body"]["from"] = "card"
    assert rule not in send_errand._act_steps("custom", "publish")
