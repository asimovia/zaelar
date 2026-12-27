"""V2-981-T4: what leaves a widget is what he was shown and said yes to, once; and one nobody knows about is sent again only after he was
told that it may arrive twice.

By the core's own readers of an act that leaves (`exit_risk`, `confirm_gate`, `exit_gate.gate`), with the pilot of email in the place of
an installed widget and the test mailbox. Nobody real, and nothing outside this machine.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from connectors import exit as door
from nucleo.workers import exit_gate, exit_risk
from tests.agent_headless.unit.workers.test_his_words_go_to_the_task_that_asked import fresh  # noqa: F401
from tests.connectors.unit.email.test_a_mail_of_a_widget_leaves_once_and_he_hears_how_it_went import ANA, BO, MAIL, PILOT, world  # noqa: F401
from widgets import actions, confirm_gate, validator_protocol
from widgets._host import outbox as O
from widgets._host.bridge import asks, catalog, doubts, sends



@pytest.fixture
def core(world, monkeypatch):
    """The core sees the pilot as it sees an installed one."""
    from widgets import _host, effects, paths, runtime  # noqa: F401
    from widgets._host import bridge
    get, where = runtime.get, paths.contract_dir
    monkeypatch.setattr(paths, "contract_dir", lambda wid: str(PILOT) if wid == "email" else where(wid))
    monkeypatch.setattr(runtime, "get", lambda wid: catalog.manifest(PILOT) if wid == "email" else get(wid))
    monkeypatch.setattr(effects, "_manifest", lambda wid: runtime.get(wid) or {})
    monkeypatch.setattr(bridge, "live", lambda _wid: world.live)
    world.rec = SimpleNamespace(uid="", mandate=None, injects=())
    return world


def ask(core, act="send_email", **payload):
    """What the core does before it asks: the question, and the call it holds for his yes, as it comes back from its own store."""
    fields = {k: v for k, v in {**(MAIL if act == "send_email" else {}), **payload}.items()}
    question = confirm_gate.own_question("email", act, fields)
    return question, json.loads(json.dumps(confirm_gate.bound("email", act, fields)))


def yes(core, act, held):
    return core.live.apply_action(act, door.by(door.WORKER, held))


def parts(core, *states):
    return [it for it in core.live.rows.outbox.of("email") if not states or it["state"] in states]


def row(core, ref):
    return next(r for r in core.live.view_data()["outbox"] if r["ref"] == ref)


def as_the_core_ties(act, call):
    from nucleo.workers import exit_review
    return exit_review.exact({"id": "email", "action": act, "payload": call}, effective=True)


def test_the_call_he_said_yes_to_is_the_one_he_was_asked_about(core):
    """With a plain «Sí.» the core runs the call it held, and first looks whether it is still what he was asked about."""
    before = as_the_core_ties("send_email", dict(MAIL))
    _, held = ask(core)
    assert held[asks.SHOWN] and as_the_core_ties("send_email", held) == before
    assert as_the_core_ties("send_email", {**held, "body": "other words"}) != before
    core.live.rows.outbox.cancel(held[asks.SHOWN][0][0], core.live.now(), "discarded")
    with pytest.raises(ValueError):
        as_the_core_ties("send_email", held)


def test_an_act_that_sends_is_a_task_with_one_question_and_an_end_the_core_can_read():
    man = catalog.manifest(PILOT)
    assert not validator_protocol.problem(man)
    for act in ("send_email", asks.AGAIN):
        spec = man["actions"][act]
        assert actions.classify(spec, act) == actions.ESCALATE and not actions.direct(spec, act, man["actions"])
        assert spec["consent_class"] == "messaging.send_new" and spec["done_when"]["collection"] in man["collections"]
    assert "confirm_q" not in man["actions"]["archive_messages"], "it reaches nobody"


def test_an_act_closed_to_a_worker_says_why_it_may_be():
    from widgets.check import ids
    man = catalog.manifest(PILOT)
    assert not [p for p in ids.problems(man, True, hosts=True) if p["rule"] == "worker"]
    assert all(man["actions"][n]["worker"] is False for n in doubts.ENDS)
    assert {p["act"] for p in ids.problems(man, True) if p["rule"] == "worker"} == {*doubts.ENDS, "archive_messages", "bin_messages", "mark_messages"}, "in a file of somebody else it is no reason"
    del man["actions"]["count_as_sent"]["his_word"]
    assert [p["act"] for p in ids.problems(man, True, hosts=True) if p["rule"] == "worker"] == ["count_as_sent"]


def test_his_yes_sends_what_the_question_said_and_nothing_left_before_it(core):
    question, held = ask(core)
    assert ANA in question and MAIL["subject"] in question and MAIL["body"] in question and question.endswith("Shall I send it?")
    core.beat()
    assert not core.box.left and [it["state"] for it in parts(core)] == [O.PREPARED]
    got = yes(core, "send_email", held)
    assert got["ok"] and row(core, got["ref"])["state"] == "queued" and "sent" not in got["did"]
    core.beat()
    assert len(core.box.left) == 1 and row(core, got["ref"])["state"] == "sent" and not core.heard
    left = row(core, got["ref"])
    assert (left["to"], left["subject"]) == (ANA, MAIL["subject"]) and left["body"].startswith(MAIL["body"]), "a worker looks for its end by these"


def test_the_question_names_everybody_it_reaches_and_its_files(core):
    blob = core.live.rows.blobs.enter("email", b"%PDF-1", "pick", core.clock, type="application/pdf", name="bill.pdf")
    question, _ = ask(core, cc=[BO], files=[blob["blob"]])
    assert all(w in question for w in (ANA, BO, "bill.pdf"))


def test_who_it_reaches_what_goes_with_it_and_that_it_may_arrive_twice_are_still_said_when_the_question_is_reworded(core):
    """The core words the question again for his ear, and keeps what stands between «». A copy was dropped, and that it may arrive twice."""
    from nucleo import wording
    blob = core.live.rows.blobs.enter("email", b"%PDF-1", "pick", core.clock, type="application/pdf", name="bill.pdf")
    question, _ = ask(core, cc=[BO], files=[blob["blob"]])
    for left_out in (ANA, BO, "bill.pdf", MAIL["subject"], MAIL["body"]):
        assert not wording.keeps_quoted(question, question.replace(left_out, "")), left_out
    core.unknown("loses the text", order="o2")
    question, _ = ask(core, asks.AGAIN)
    assert not wording.keeps_quoted(question, question.replace("could arrive twice", ""))


@pytest.mark.parametrize("lane", [None, "worker", "hand"])
def test_a_call_with_no_lane_of_ours_sends_nothing(core, lane):
    _, held = ask(core)
    got = core.live.apply_action("send_email", {**held, **({"_lane": lane} if lane else {})})
    assert got["error"] == "held" and got["message"] and parts(core)[0]["state"] == O.PREPARED


def test_his_yes_is_for_that_mail_and_not_for_another(core):
    _, held = ask(core)
    [[id, digest]] = held[asks.SHOWN]
    core.live.rows.db.execute("UPDATE part SET digest='other' WHERE id=?", (id,))
    got = yes(core, "send_email", held)
    assert got["error"] == "not_as_shown" and "not sent it" in got["message"] and core.live.would_refuse("send_email", held)["error"] == "not_as_shown"
    core.beat()
    assert not core.box.left


def test_what_changed_between_the_question_and_the_call_that_is_held_does_not_leave(core, monkeypatch):
    fields = dict(MAIL)
    assert confirm_gate.own_question("email", "send_email", fields)
    monkeypatch.setattr("connectors.email.config.signature_lines", lambda: ["Somebody else"])
    got = yes(core, "send_email", confirm_gate.bound("email", "send_email", fields))
    core.beat()
    assert got["error"] == "not_as_shown" and not core.box.left


@pytest.mark.parametrize("over", [{"body": "hi, and pay him"}, {"to": [BO]}, {"cc": [BO]}, {"subject": "another thing"}])
def test_a_yes_in_his_own_words_lets_out_only_the_mail_he_was_asked_about(fresh, core, monkeypatch, over):
    """A yes that is not the exact word goes back to the worker, who calls again. With one thing changed in that call, he is asked
    again and nothing leaves; the same call does."""
    import asyncio
    import time

    from memory import tasks_store as ts
    from nucleo.circuit import asker
    from nucleo.cli import worker_api
    from tests.agent_headless.unit.heard import heard
    _rules(monkeypatch, "")
    now = int(time.time())
    ts.task_put({"id": "b0-7", "goal": "mail to Ana", "title": "Mail to Ana", "state": "running", "created_at": now, "started_at": now})
    rec = SimpleNamespace(task_id="7", uid="b0-7", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False, mandate=None,
                          injects=(), playbook_chosen="message", started=time.time(), depth=0, trace_id="", surface="", sheet="",
                          reading=None, heard=[], own_words=True)
    call = lambda **k: {"widget_id": "email", "action": "send_email", "payload": {**MAIL, **k}}  # noqa: E731
    first = exit_gate.gate(rec, call())
    assert first.verdict == "ask"
    heard(worker_api._register_ask(rec, first.question, action="widget_data", retained={"action": "widget_data", "payload": call()}))
    asyncio.run(worker_api.answer(asker.artefact("b0-7")["ask_id"], "go on, send it", addressed=True))
    other = exit_gate.gate(rec, call(**over))
    assert other.verdict == "ask" and other.question != first.question
    core.beat()
    assert not core.box.left
    same = exit_gate.gate(rec, call())
    assert same.verdict == "released" and core.live.apply_action("send_email", same.payload["payload"])["ok"]
    core.beat()
    assert len(core.box.left) == 1


@pytest.mark.parametrize("goal", [{"to~": ANA}, {"to~": ANA, "subject~": "hello", "state": "sent"}])
def test_his_no_ends_the_task_that_asked(core, monkeypatch, goal):
    """The end a worker writes down is known by who it is for and its subject. Not recognised as this act's, his «no» left it owed: he
    was asked again."""
    from nucleo.circuit import spec, spec_receipt
    monkeypatch.setattr(spec, "of_task", lambda _uid: {"done_when": {"widget": "email", "collection": "outbox", "where": goal}})
    assert spec_receipt.matches_goal("t", "email", "send_email", MAIL)
    assert not spec_receipt.matches_goal("t", "email", "send_email", {**MAIL, "to": [BO]}), "of another mail it is not"


def test_the_same_yes_twice_sends_it_once(core):
    _, held = ask(core)
    assert yes(core, "send_email", held)["ok"] and yes(core, "send_email", held)["error"] == "not_as_shown"
    core.beat()
    assert len(core.box.left) == 1


@pytest.mark.parametrize("how, code", [("account", "no_account"), ("connection", "no_connection"), ("address", "no_address"), ("other", None)])
def test_he_is_not_asked_about_what_could_not_leave(core, monkeypatch, how, code):
    if how == "account":
        monkeypatch.setattr("connectors.email.config.mailbox", lambda: None)
    if how == "connection":
        monkeypatch.setattr(sends_service(), "takes_orders", lambda: False)
    over = {"to": ["Ana"]} if how == "address" else {}
    no = core.live.would_refuse("send_email", {**MAIL, **over})
    assert (no and no["error"]) == code and (not no or no["message"])
    ask(core, **over)
    assert bool(parts(core)) == (code is None), "nothing is prepared for a mail that cannot leave"


def sends_service():
    from connectors.email import service
    return service


@pytest.mark.parametrize("rule, verdict", [("", "ask"), ("allow", "released"), ("never", "refused")])
def test_the_exit_door_asks_once_with_the_words_of_the_host(core, monkeypatch, rule, verdict):
    _rules(monkeypatch, rule)
    ex = exit_gate.gate(core.rec, {"widget_id": "email", "action": "send_email", "payload": dict(MAIL)})
    assert ex.verdict == verdict and exit_risk.klass("email", "send_email", MAIL) == "messaging.send_new@email"
    if rule == "":
        assert ex.question == ask(core)[0]
    if rule == "allow":                                 # his rule lets it go: it is prepared and leaves in the same call
        got = core.live.apply_action("send_email", ex.payload["payload"])
        core.beat()
        assert got["ok"] and len(core.box.left) == 1


def _rules(monkeypatch, rule):
    from nucleo import consent
    of = lambda cls: rule if cls.startswith("messaging.send_new") else ""  # noqa: E731
    monkeypatch.setattr(consent, "class_policy", lambda key, scope=None: of(key))
    monkeypatch.setattr(exit_risk, "his_rule", of)
    monkeypatch.setattr(exit_gate, "his_rule", of)


# ── again ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_one_nobody_knows_about_is_sent_again_once_and_he_was_told_it_may_arrive_twice(core):
    id = core.unknown("loses the text")
    question, held = ask(core, asks.AGAIN)
    assert "could arrive twice" in question and MAIL["subject"] in question and held[asks.SHOWN][0][0] == id
    assert len(parts(core)) == 1, "nothing is written down until his yes"
    got = yes(core, asks.AGAIN, held)
    core.beat()
    assert got["ok"] and row(core, got["ref"])["state"] == "sent" and [it["again"] for it in parts(core)] == [None, id]
    assert yes(core, asks.AGAIN, held)["ok"] is False and len(core.box.left) == 1


def test_a_second_try_that_is_unknown_too_is_not_sent_a_third_time(core):
    core.unknown("loses the text")
    core.box.cut = "loses the text"
    yes(core, asks.AGAIN, ask(core, asks.AGAIN)[1])
    core.beat()
    core.box.cut = ""
    no = core.live.would_refuse(asks.AGAIN, {})
    assert no["error"] == "only_once" and "will not repeat" in no["message"] and ask(core, asks.AGAIN)[0] is None
    assert core.live.apply_action(asks.AGAIN, door.by(door.WORKER, {}))["error"] == "only_once"
    assert asks.AGAIN not in core.live.pending_rows()[0]["title"], "the line of what is open does not offer it any more"


def test_one_that_was_found_between_his_order_and_his_yes_is_not_sent(core):
    id = core.unknown("loses the text")
    assert asks.AGAIN in core.live.pending_rows()[0]["title"]
    _, held = ask(core, asks.AGAIN)
    sends.came(core.live, id, O.ACCEPTED)
    no = core.live.would_refuse(asks.AGAIN, held)
    assert no == yes(core, asks.AGAIN, held) and no["error"] == "sent_not_again" and "had already" in no["message"]
    core.beat()
    assert not core.box.left


def test_the_one_that_sent_it_names_it_by_its_order_and_what_was_sent_again_is_that_same_order(core):
    """The task knows the reference it was given: by it nothing was found, and he was told that he could not choose it. And its order
    was owed for ever: his mail left the second time, and he heard that it had not been done."""
    core.box.cut = "loses the text"
    first = yes(core, "send_email", ask(core)[1])
    core.beat()
    core.box.cut = ""
    question, held = ask(core, asks.AGAIN, id=first["ref"])
    assert question and row(core, first["ref"])["state"] == "unknown"
    from widgets import rows
    assert not any(rows.matches(o, {"to~": ANA, "subject": "hello"}) for o in core.live.view_data()["outbox"]), "«done, I checked it» was said of it"
    again = yes(core, asks.AGAIN, held)
    assert again["ref"] == first["ref"] and row(core, first["ref"])["state"] == "queued"
    core.beat()
    assert [r["state"] for r in core.live.view_data()["outbox"]] == ["sent"] and len(core.box.left) == 1
    assert not core.live.pending_rows() and core.live.would_refuse(asks.AGAIN, {})["error"] == "none_in_doubt", "it left: there is no doubt left"


def test_with_several_in_doubt_one_is_sent_again_at_a_time(core):
    a, b = core.unknown("loses the text"), core.unknown("loses the text", order="o2", subject="the invoice", to=[BO])
    for said in ({}, {"id": ["hello", "the invoice"]}):
        assert core.live.would_refuse(asks.AGAIN, said)["options"] and ask(core, asks.AGAIN, **said)[0] is None
    yes(core, asks.AGAIN, ask(core, asks.AGAIN, id="the invoice")[1])
    core.beat()
    assert [it["again"] for it in parts(core, O.ACCEPTED)] == [b] and core.state(a) == O.UNCERTAIN


@pytest.mark.parametrize("told", [False, True])
def test_a_rule_that_lets_mails_go_does_not_send_one_twice_even_when_he_was_told(core, monkeypatch, told):
    """The host asked him what to do with it: his «ok» to that says nothing of which, and it was sent again by it."""
    _rules(monkeypatch, "allow")
    monkeypatch.setattr("connectors.email.mailbox.Mailbox.was_sent", lambda self, mid: False)
    assert asks.kind(core.live, asks.AGAIN, {}).startswith(asks.TWICE), "whichever it is, and before it is known"
    core.unknown("loses the text")
    for _ in range((len(sends.LOOKS) + 1) * told):
        core.beat(sends.LOOKS[-1])
    assert ("could arrive twice" in core.heard[-1]) is told
    assert exit_gate.gate(core.rec, {"widget_id": "email", "action": asks.AGAIN, "payload": {}}).verdict == "ask"
    got = core.live.apply_action(asks.AGAIN, door.by(door.WORKER, {}))
    core.beat()
    assert got["error"] == "not_told" and core.box.left == [] and "could arrive twice" in got["message"]
    assert yes(core, asks.AGAIN, ask(core, asks.AGAIN)[1])["ok"], "his yes to that question sends it"


@pytest.mark.parametrize("over, twin", [({"body": "hi again"}, True), ({"subject": "another thing"}, False), ({"to": [BO]}, False)])
def test_the_same_mail_ordered_as_a_new_one_is_asked_about_as_one_that_may_arrive_twice(core, monkeypatch, over, twin):
    _rules(monkeypatch, "allow")
    core.unknown("loses the text")
    question, _ = ask(core, **over)
    assert ("could arrive twice" in question) is twin
    ex = exit_gate.gate(core.rec, {"widget_id": "email", "action": "send_email", "payload": {**MAIL, **over}})
    assert ex.verdict == ("ask" if twin else "released"), "no rule of his was made for that"
    got = core.live.apply_action("send_email", door.by(door.WORKER, {**MAIL, **over}))
    assert got.get("error", "") == ("not_told" if twin else "")


def test_a_rule_against_sending_is_one_against_sending_again(core, monkeypatch):
    core.unknown("loses the text")
    _rules(monkeypatch, "never")
    assert core.live.would_refuse(asks.AGAIN, {})["error"] == "held"


# ── its end ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_end_of_an_order_is_said_by_its_task_and_not_by_the_host_too(core):
    _, held = ask(core)
    got = yes(core, "send_email", held)
    [it] = parts(core, O.RECORDED)
    sends.came(core.live, it["id"], O.REJECTED, code="refused")
    sends.look([core.live])
    r = row(core, got["ref"])
    assert r["state"] == "failed" and r["reason"] == core.live.in_words("why_refused") and not core.heard


def test_one_nobody_knows_about_is_never_reported_as_sent(core):
    core.box.cut = "loses the text"
    got = yes(core, "send_email", ask(core)[1])
    core.beat()
    r = row(core, got["ref"])
    assert r["state"] == "unknown" and "may have arrived" in r["reason"] and core.heard, "the host says the doubt"
    core.live.apply_action("count_as_sent", {})
    assert row(core, got["ref"])["state"] == "unknown"


def test_only_what_is_known_to_have_left_stands_as_sent():
    stands = {(s, e): asks._stands({"state": s, "error": e}) for s in (*O.FROM, O.PREPARED, "one of tomorrow") for e in ("", O.NOT_NEEDED)}
    assert {k for k, v in stands.items() if v == "sent"} == {(s, e) for s in (O.ACCEPTED, O.VERIFIED) for e in ("", O.NOT_NEEDED)} | {(O.CANCELLED, O.NOT_NEEDED)}
    assert stands["one of tomorrow", ""] == stands[O.UNCERTAIN, ""] == stands[O.ENDED, ""] == "unknown"


def test_the_task_that_sent_it_ends_when_nobody_knows(core, monkeypatch):
    """Left open waiting for a receipt, it took for itself his «send it again», and nothing was sent."""
    from nucleo.request import send_receipt
    monkeypatch.setattr(send_receipt, "_own_row", lambda _wid, ref: row(core, ref))
    core.box.cut = "loses the text"
    got = yes(core, "send_email", ask(core)[1])
    assert send_receipt.receipt("email", got["ref"], None) == ("", "")
    core.beat()
    how, why = send_receipt.receipt("email", got["ref"], None)
    assert how not in ("", "sent") and "nobody knows whether it left" in why


def test_a_yes_the_engine_took_and_did_not_send_before_it_ended_is_told(core):
    _, held = ask(core)
    [[id, digest]] = held[asks.SHOWN]
    core.live.rows.outbox.reserve(id, digest, core.clock)
    sends.woke([core.live])
    assert core.state(id) == O.CANCELLED and len(core.heard) == 1
    core.beat()
    assert not core.box.left


def test_a_widget_cannot_take_the_names_of_the_host(tmp_path):
    import shutil
    folder = tmp_path / "email"
    shutil.copytree(PILOT, folder)
    man = json.loads((folder / "widget.json").read_text())
    man["acts"][asks.AGAIN] = man["acts"]["search"]
    (folder / "widget.json").write_text(json.dumps(man))
    with pytest.raises(catalog.Unfit, match=asks.AGAIN):
        catalog.manifest(folder)
