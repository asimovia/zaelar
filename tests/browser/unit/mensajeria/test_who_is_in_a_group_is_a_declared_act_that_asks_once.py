"""Who is in one of his groups is a declared act of the messaging card, asked once (2026-11-21).

The operator asked to manage a group as its administrator: add people to it, remove them. Nothing could: the card
had `create_group` and `leave_group` only. `add_to_group` and `remove_from_group` are two declared verbs over ONE
handler beside `create_group`: the group found the way leaving one finds it (one group, in his list), the people by
the same search creating one uses, the group's own queue and lane, one outbox row, the group's chat row echoed with
the order's `ref` as its receipt. Its event type asks once; the connector sends each person as the phone the session
knows (`/group/participants`, `phoneJid`), and a failure names who, once.
"""
from __future__ import annotations

import asyncio

import pytest

WA_TRIP = "120363600000020@g.us"
LID = "10000000000001@lid"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    db = md.load_db()
    db["chat_index"] = {"whatsapp": {"rows": {WA_TRIP: {"chatId": WA_TRIP, "name": "w_trip", "kind": "group", "ts": 1}}}}
    md.store.save(md.WIDGET_ID, db)
    monkeypatch.setattr(md._outbound, "resolve_target",
                        lambda p: {"ok": True, "to": LID, "chatId": LID, "name": str(p.get("contact")), "contactId": "c1"}
                        if p.get("contact") == "w_ana" else {"ok": False, "error": "no lo encuentro"})
    return md


@pytest.mark.parametrize("act, op", [("add_to_group", "add"), ("remove_from_group", "remove")])
def test_each_verb_is_declared_and_asks_once_by_its_event_type(act, op):
    from nucleo.events import vocabulary
    from nucleo.workers import exit_risk
    from widgets import runtime
    spec = runtime.get("mensajeria")["actions"][act]
    assert spec["consent_class"] == "messaging.group_members" and spec["always_leaves"] is True
    assert "{members}" in spec["confirm_q"] and "{group}" in spec["confirm_q"] and len(spec["desc"]) <= 220
    t = vocabulary.of("messaging.group_members")
    assert t and t.direction == vocabulary.OUT and t.owner == ""     # a task's act, not the message owner's
    assert exit_risk.asks_by_itself("mensajeria", act, {"group": "w_trip", "members": ["w_ana"]})


@pytest.mark.parametrize("act, op", [("add_to_group", "add"), ("remove_from_group", "remove")])
def test_the_order_is_the_group_queues_own_with_its_group_and_people(box, act, op):
    r = box.apply_action(act, {"group": "w_trip", "members": ["w_ana"]})
    assert r["ok"] is True, r
    order = box.load_db()["pending_group"][-1]
    assert order["op"] == op and order["chatId"] == WA_TRIP and order["platform"] == "whatsapp"
    assert [m["chatId"] for m in order["members"]] == [LID]
    assert [o["ref"] for o in box.load_db()["outbox"]] == [order["ref"]]


@pytest.mark.parametrize("payload, why", [({"group": "w_nowhere", "members": ["w_ana"]}, "no está"),
                                          ({"group": "w_trip", "members": ["w_nobody"]}, "w_nobody")])
def test_a_group_not_found_or_a_person_not_reached_refuses_before_anything_is_queued_or_asked(box, payload, why):
    from widgets import contract
    r = box.apply_action("add_to_group", payload)
    assert r["ok"] is False and why in r["error"] and not box.load_db().get("pending_group")
    no = contract.would_refuse("mensajeria", "add_to_group", payload)
    assert no and why in no["error"]


def test_the_question_names_the_group_and_the_people_as_found(box):
    from nucleo.workers import exit_risk
    q = exit_risk.ready_question("mensajeria", "remove_from_group", {"group": "w_trip", "members": ["w_ana"]})
    assert "w_trip" in q and "w_ana" in q


# ── the connectors ──────────────────────────────────────────────────────────────────────────────────────────────

class _Inbox:
    def __init__(self, orders):
        self._orders = orders

    def drain(self):
        out, self._orders = self._orders, []
        return out


def test_whatsapp_changes_the_group_by_its_members_op_and_echoes_the_receipt(monkeypatch):
    from connectors.messaging import ingest
    from connectors.whatsapp import client, service as wa
    seen, echoed, notes = [], [], []

    async def participants(gid, action, members):
        seen.append((gid, action, list(members)))
        return {"id": gid, "done": len(members)}

    async def create(*a, **k):
        raise AssertionError("a members order never creates a group")
    monkeypatch.setattr(client, "group_participants", participants)
    monkeypatch.setattr(client, "create_group", create)
    monkeypatch.setattr(ingest, "publish_chats", lambda p, rows, **k: echoed.append(rows))
    monkeypatch.setattr(wa, "_note", lambda t: notes.append(t))
    monkeypatch.setattr(wa, "_group_inbox", _Inbox([{"platform": "whatsapp", "ref": "r7", "op": "remove",
                                                     "chatId": WA_TRIP, "name": "w_trip",
                                                     "members": [{"chatId": LID, "to": LID, "name": "w_ana"}]}]))
    asyncio.run(wa._drain_groups())
    assert seen == [(WA_TRIP, "remove", [LID])]
    assert echoed and echoed[0][0]["ref"] == "r7" and echoed[0][0]["chatId"] == WA_TRIP and notes == []


def test_whatsapp_a_person_it_did_not_take_is_named_once(monkeypatch):
    from connectors.messaging import ingest
    from connectors.whatsapp import client, service as wa
    failed = []

    async def participants(gid, action, members):
        raise client.BridgeError("POST /group/participants → 422", status=422, error="not_taken", data={"unknown": [LID]})
    monkeypatch.setattr(client, "group_participants", participants)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda order, reason: failed.append(reason))
    monkeypatch.setattr(wa, "_group_inbox", _Inbox([{"platform": "whatsapp", "ref": "r8", "op": "add",
                                                     "chatId": WA_TRIP, "name": "w_trip",
                                                     "members": [{"chatId": LID, "to": LID, "name": "w_ana"}]}]))
    asyncio.run(wa._drain_groups())
    assert len(failed) == 1 and "w_ana" in failed[0] and "422" not in failed[0] and "POST" not in failed[0]


def test_the_bridge_changes_members_by_phone_and_names_the_ones_it_cannot():
    import pathlib
    import re
    raw = pathlib.Path("connectors/whatsapp/bridge/bridge.js").read_text(encoding="utf-8")
    assert "// ZAELAR-PATCH (group members): add people" in raw
    src = re.sub(r"//[^\n]*", "", raw)
    body = src[src.index("app.post('/group/participants'"):src.index("app.post('/group/leave'")]
    for needle in ("await phoneJid(p)", "sock.groupParticipantsUpdate(jid, phones.map(([, pj]) => pj), action)",
                   "error: 'no_phone', unknown", "error: 'not_taken', unknown: refused"):
        assert needle in body, needle


def test_disarmed_a_standard_level_and_an_allow_policy_would_run_it_without_asking(monkeypatch):
    from nucleo import consent
    from nucleo.events import vocabulary
    from nucleo.workers import exit_risk
    t = vocabulary.of("messaging.group_members")
    monkeypatch.setitem(vocabulary._BY_NAME, "messaging.group_members", t._replace(level="standard"))
    monkeypatch.setattr(consent, "class_policy", lambda cls: "allow")
    assert not exit_risk.asks_by_itself("mensajeria", "add_to_group", {"group": "w_trip", "members": ["w_ana"]})


def test_the_genesis_default_for_who_is_in_a_group_is_ask():
    import json
    import pathlib
    g = json.loads((pathlib.Path(__file__).parents[4] / "nucleo" / "genesis.json").read_text())
    assert g["consent"]["classes"]["messaging.group_members"] == "ask"
