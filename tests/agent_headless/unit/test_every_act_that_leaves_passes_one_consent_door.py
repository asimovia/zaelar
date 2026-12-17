"""V2-805 — every act that reaches the real world passes the ONE consent door, and his rules override its defaults.

The class: five doors still decided on their own after V2-800 — an errand's reply under its mandate, a cluster
message (whose gate only covered connecting), a worker's click on a booking or payment (the browser's own gate),
the agenda's invitation (a follow-up, kept), and a spoken rule that could only move the GLOBAL knob, so «no me pidas
confirmación para mandar correos» changed what a booking did and could not target one channel.

Generic by construction: four channels (email, WhatsApp, a MeshKore cluster, a website), Spanish and English rules,
a rule that adds friction and one that removes it.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo import consent
from widgets import store as wstore
from tests.outbound_lane import his_hand  # noqa: F401,E402 — these tests run the card's own acts, as his hand

BOOKING = {"commits": "web.commit"}       # what the tab's driver declares about the click that books


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path / "widgets"))
    monkeypatch.setattr(wstore, "_last_hash", {})
    from widgets.contactos import data as cd
    cd.apply_action("add_contact", {"name": "Rowan Pike", "phone": "+34600111222"})
    cd.apply_action("set_channel", {"contactId": "c1", "platform": "whatsapp", "handle": "+34600111222"})
    monkeypatch.setattr(consent, "_overrides_path", lambda: tmp_path / "consent.json")
    consent._reset_for_tests()
    _forget_cluster_questions()
    yield
    _forget_cluster_questions()
    consent._reset_for_tests()


def _forget_cluster_questions() -> None:
    """A held cluster send waits on a row of the shared ledger (V2-857 phase 3): none waits for the next test."""
    from nucleo.circuit import ledger
    from connectors.meshkore.send_gate import NATIVE_CLUSTERS
    from nucleo.request import consent_ask, model as rq
    rq._TURN.set(None)               # a gate called outside a turn begins one in this context: it goes with the test
    for _ in range(20):
        a = consent_ask.open_for_widget(NATIVE_CLUSTERS)
        if a is None:
            return
        ledger.store().task_forget(a["task_id"])


def _email():
    from nucleo.acts import frontend
    return frontend.action_verdict("mensajeria", "send_draft", {"contact": "hospitality@example.com"})


def _whatsapp():
    from nucleo.acts import frontend
    return frontend.action_verdict("mensajeria", "send_draft", {"contact": "Rowan Pike"})


def _cluster():
    from connectors.meshkore import send_gate
    return send_gate.verdict()


def _booking():
    return consent.decide_act(BOOKING["commits"])        # the rule the browser's door reads (`click_gate.may_act`)


def _drafts():
    from widgets.mensajeria import data
    data.apply_action("draft", {"contact": "hospitality@example.com", "text": "Hola"})
    data.apply_action("draft", {"contact": "Rowan Pike", "text": "See you at 4"})


def _asks(v) -> bool:
    return consent.asks(v)


# ── one door, one decision ───────────────────────────────────────────────────────────────────────────────

def test_an_email_a_whatsapp_a_cluster_message_and_a_booking_submit_share_one_decision(monkeypatch):
    _drafts()
    keys = []
    real = consent.decide

    def _spy(**kw):
        keys.append(kw.get("policy_key"))
        return real(**kw)
    monkeypatch.setattr(consent, "decide", _spy)
    defaults = [_asks(_email()), _asks(_whatsapp()), _asks(_cluster()), _asks(_booking())]
    assert keys == ["messaging.send_new@email", "messaging.send_new@whatsapp", "messaging.send_new@meshkore",
                    "web.commit"], keys
    assert defaults == [False, False, False, True], "the defaults are the ones each door had before — none moved"
    consent.set_class("messaging.send_new", "ask")          # «pregúntame antes de mandar mensajes»
    assert [_asks(_email()), _asks(_whatsapp()), _asks(_cluster())] == [True, True, True]
    consent.set_class("web.commit", "allow")                # «no me pidas confirmación para reservar»
    assert not _asks(_booking())
    assert _asks(_cluster()), "a rule for bookings never reaches a message"


def test_a_payment_click_stays_its_own_class_and_an_undeclared_type_never_runs():
    from widgets.navegador import click_gate
    consent.set_class("web.commit", "allow")
    assert asyncio.run(click_gate.may_act("t1", BOOKING)) == (True, "")
    ok, why = asyncio.run(click_gate.may_act("t1", {"commits": "payment.authorize"}))
    assert not ok and "payment.authorize" in why, "allowing bookings does not allow money to move"
    ok, why = asyncio.run(click_gate.may_act("t1", {"commits": "anything.else"}))
    assert not ok and "web.commit" in why, "a type the vocabulary does not declare is refused, with the ones it takes"


# ── a spoken rule names ONE channel ──────────────────────────────────────────────────────────────────────
# V2-806: the sentence is understood once by `rules.shape` (scripted here); the row it writes is scoped to the
# channel it names, and a removal names the row by id.

def _shaped(monkeypatch, plan: dict, sentence: str) -> dict:
    import json
    from rules import shape
    monkeypatch.setattr(shape, "_chat", lambda system, user: json.dumps(plan))
    return shape.write(sentence)


@pytest.mark.parametrize("rule,channel", [
    ("no me pidas confirmación para mandar correos", "email"),
    ("don't ask for confirmation for whatsapps", "whatsapp"),
    ("no me pidas permiso para escribir al cluster", "meshkore"),
])
def test_a_scoped_spoken_rule_removes_confirmation_for_that_channel_only(monkeypatch, rule, channel):
    _drafts()
    consent.set_class("messaging.send_new", "ask")
    before = consent.ask_at()
    res = _shaped(monkeypatch, {"op": "add", "say": "ok", "rows": [
        {"scope": f"messaging/{channel}/send_new", "kind": "gate", "key": "consent", "value": "allow"}]}, rule)
    assert [r["scope"] for r in res["stored"]] == [f"messaging/{channel}/send_new"]
    assert consent.ask_at() == before, "a rule about one channel never moves the global knob"
    verdicts = {"email": _email(), "whatsapp": _whatsapp(), "meshkore": _cluster()}
    assert not _asks(verdicts.pop(channel)), f"{channel} no longer asks"
    assert all(_asks(v) for v in verdicts.values()), "every other channel keeps his rule"
    assert _asks(_booking())
    _shaped(monkeypatch, {"op": "remove", "remove": [res["stored"][0]["id"]], "say": "ok"}, "olvida esa regla")
    assert consent.class_policy(f"messaging.send_new@{channel}") == "ask", "retired: the bare class rules again"


def test_a_scoped_rule_that_adds_friction_keeps_its_reach(monkeypatch):
    _drafts()
    _shaped(monkeypatch, {"op": "add", "say": "ok", "rows": [
        {"scope": "messaging/whatsapp/send_new", "kind": "gate", "key": "consent", "value": "ask"}]},
            "pregúntame siempre antes de mandar un whatsapp")
    assert _asks(_whatsapp()) and not _asks(_email())


def test_a_send_he_ordered_reads_his_rule_even_when_its_manifest_runs_it_fast():
    from nucleo.acts import frontend
    from widgets import actions as wa
    payload = {"contact": "hospitality@example.com", "text": "Hola"}
    assert frontend.action_mode_now("mensajeria", "send_to", payload, runner=False) == wa.FAST
    consent.set_class("messaging.send_new@email", "ask")
    assert frontend.action_mode_now("mensajeria", "send_to", payload, runner=False) == wa.CONFIRM
    assert frontend.action_mode_now("mensajeria", "send_to", {"contact": "Rowan Pike", "text": "hi"}, runner=False) == wa.FAST


# ── a cluster message: the gate is WIRED, and a yes from any channel resolves the same row ──────────────

class _Mgr:
    def __init__(self):
        self.sent = []

    def has(self, name):
        return name == "arena"

    def names(self):
        return ["arena"]

    def get(self, name):
        return None

    async def send(self, name, to=None, text=None, media=None, payload=None):
        self.sent.append((name, to, text))


def _bridge():
    from connectors.meshkore.bridge import ClusterBridge
    m = _Mgr()
    return ClusterBridge(m, brain=None), m


def _held_cluster_question():
    """The open question the held cluster send waits on (V2-857 phase 3: on a ROW, never in this process's memory)."""
    from nucleo.circuit import asker
    from connectors.meshkore.send_gate import NATIVE_CLUSTERS
    from nucleo.request import consent_ask
    a = consent_ask.open_for_widget(NATIVE_CLUSTERS)
    return a, ((asker.artefact(a["task_id"]).get("retained") or {}) if a else {})


def test_a_cluster_message_goes_through_the_door_and_his_ask_rule_holds_it():
    b, m = _bridge()
    asyncio.run(b.dispatch("cluster.send", {"name": "arena", "data": {"text": "hello team"}}))
    assert m.sent == [("arena", None, "hello team")], "the default sends, as before"
    consent.set_class("messaging.send_new@meshkore", "ask")
    asyncio.run(b.dispatch("cluster.send", {"name": "arena", "data": {"text": "second line"}}))
    assert len(m.sent) == 1, "his rule for the cluster holds the message"
    a, ret = _held_cluster_question()
    assert a is not None, "the held send waits on a row, and the tab's question IS that row"
    op = ret.get("op") or {}
    assert ret.get("kind") == "cluster" and op["action"] == "cluster_send" and op["payload"]["text"] == "second line"
    assert "external.send" in (op.get("effects") or []), "a held cluster send LEAVES: a long «ok …» is not its yes"


@pytest.mark.parametrize("channel", ["voice_or_chat", "clusters_tab"])
def test_a_yes_resolves_the_same_cluster_row_whatever_channel_it_came_from(channel, monkeypatch):
    from connectors import meshkore
    from connectors.meshkore import send_gate
    b, m = _bridge()
    monkeypatch.setattr(meshkore, "dispatch_tag", lambda tag, extra: b.dispatch(tag, extra))
    consent.set_class("messaging.send_new@meshkore", "ask")
    assert send_gate.gate("arena", None, "held line") == "held"
    a, _ret = _held_cluster_question()
    assert a is not None
    if channel == "voice_or_chat":     # his yes, bound by the brief to the question's declared yes (`#0`)
        from nucleo.cli import worker_api
        assert asyncio.run(worker_api.answer_task(a["task_id"], a["ask_id"], a["options"][0]))
    else:
        from connectors.meshkore import server_api
        for stale in ("", "old"):
            assert asyncio.run(server_api.confirm({"ok": True, "ask_id": stale})).status_code == 409
            assert not m.sent
        assert asyncio.run(server_api.confirm({"ok": True, "ask_id": a["ask_id"]})).status_code == 200
    assert m.sent == [("arena", None, "held line")], "his yes sends exactly the held row, past the door it passed"
    assert _held_cluster_question()[0] is None, "the answered question is closed: a second yes sends nothing"


STRANGER = {"who": "lena@example.org", "meeting": "Call with Rowan"}
AGREED = {"who": "rowan@example.com", "meeting": "Call with Rowan"}


def _invitation_scene(monkeypatch) -> list:
    """A meeting with Rowan on his agenda (no calendar behind it), a mail account to send from; returns the outbox."""
    import time

    from connectors.email import config as mailcfg
    from connectors.messaging import ingest
    from widgets.agenda import data as agenda, gcal
    db = agenda.load_db()
    db["meetings"] = [{"id": "m1", "title": "Call with Rowan", "date": time.strftime("%Y-%m-%d",
                       time.localtime(time.time() + 86400)), "startTime": "10:00", "endTime": "10:30",
                       "attendees": ["rowan@example.com"]}]
    wstore.save("agenda", db)
    monkeypatch.setattr(gcal, "svc", lambda: None)
    monkeypatch.setattr(mailcfg, "address", lambda: "me@example.com")
    outbox = []
    monkeypatch.setattr(ingest, "publish_send", outbox.append)
    return outbox


def _invite_after_the_door(monkeypatch):
    """What runs once the door said yes, with his «ask» rule standing: every consent read is recorded."""
    from nucleo.request import consent_ask
    from widgets.agenda import data as agenda
    consent.set_class("calendar.invite_new_party", "ask")
    reads = []
    for name in ("decide", "decide_act", "class_policy"):
        real = getattr(consent, name)
        monkeypatch.setattr(consent, name, lambda *a, _r=real, _n=name, **k: reads.append(_n) or _r(*a, **k))
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: reads.append("ask_consent"))
    return agenda.apply_action("invite", STRANGER), reads


def test_the_agenda_invitation_is_decided_once_at_the_door_and_published_after(monkeypatch):
    """A FOLLOW-UP, not a second gate: the door decides by the call's class (a third party asks by default, a guest
    already in the meeting does not, his rule moves it), and what runs after its yes never asks consent again."""
    from nucleo.acts import frontend
    from widgets import actions as wa
    outbox = _invitation_scene(monkeypatch)
    assert frontend._policy_key("agenda", "invite", {"consent_class": "calendar.invite_new_party"},
                                {"who": "stranger@example.com"}) == "calendar.invite_new_party"
    assert frontend.action_mode_now("agenda", "invite", STRANGER, runner=False) == wa.CONFIRM, "a third party is his to grant"
    assert frontend.action_mode_now("agenda", "invite", AGREED, runner=False) == wa.FAST, "the guest already in it is not"
    consent.set_class("calendar.invite_new_party", "allow")       # «invita a quien haga falta sin preguntarme»
    assert frontend.action_mode_now("agenda", "invite", STRANGER, runner=False) == wa.FAST
    res, reads = _invite_after_the_door(monkeypatch)
    assert res["ok"] and res["invited"] == ["lena@example.org"], res
    assert [(o["to"], o["ics_method"]) for o in outbox] == [("lena@example.org", "REQUEST")]
    assert reads == [], f"the invitation asked consent a second time: {reads}"


def test_the_disarm_an_invitation_that_gates_itself_asks_twice(monkeypatch):
    """Disarm: an `invite.run` that reads consent itself stops the invitation the door already let through."""
    from widgets.agenda import invite
    outbox = _invitation_scene(monkeypatch)
    real = invite.run

    def _second_gate(db, payload):
        if consent.asks(consent.decide_act("calendar.invite_new_party")):
            return {"ok": False, "error": "¿se la mando?"}
        return real(db, payload)
    monkeypatch.setattr(invite, "run", _second_gate)
    res, reads = _invite_after_the_door(monkeypatch)
    assert not res["ok"] and outbox == [] and reads, "the mutation did not take"


def test_a_workers_booking_click_goes_back_to_it_by_default_and_his_rule_decides_it():
    """The door is WIRED where the worker's mouse goes (`click_gate.may_act`): the declared type decides, his rule
    wins, and nothing waits for him or speaks to him — the act goes back to the worker, who asks."""
    from widgets.navegador import click_gate
    ok, why = asyncio.run(click_gate.may_act("t1", BOOKING))
    assert not ok and "needs his yes" in why, "a booking the worker declares is not run on the engine's own say"
    consent.set_class("web.commit", "allow")
    assert asyncio.run(click_gate.may_act("t1", BOOKING)) == (True, ""), "his «no confirmation for bookings» lets it through"
    consent.set_class("web.commit", "never")
    ok, why = asyncio.run(click_gate.may_act("t1", BOOKING))
    assert not ok and "forbids" in why, "his «never» refuses"
