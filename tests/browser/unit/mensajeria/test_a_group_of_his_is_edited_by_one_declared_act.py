"""A group of his is edited by ONE declared act (V2-955 M5c-1).

Its name, its description, a member's role and its invite link revoked are one act of the messaging card,
`edit_group`, the same for the voice and for the action door. What is offered is what the platform DECLARES
(`abilities.group` of its catalogue entry), read by the one reader — the card's code names no platform. Only what
cannot be taken back asks (a revoked link); a name, a description and a role run without a question. «He is not an
admin» refuses only on a known, dated fact; unknown, the order leaves and the platform answers.
"""
from __future__ import annotations

import json
import pathlib
import re
import time

import pytest

from tests.outbound_lane import his_hand  # noqa: F401 — the card's own acts, as his hand

ROOT = pathlib.Path(__file__).parents[4]
WA_TRIP = "120363600000020@g.us"
TG_TRIP = "-100600000311"
LID = "10000000000001@lid"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.mensajeria import data as md
    db = md.load_db()
    db["chat_index"] = {"whatsapp": {"rows": {WA_TRIP: {"chatId": WA_TRIP, "name": "w_trip", "kind": "group", "ts": 1}}},
                        "telegram": {"rows": {TG_TRIP: {"chatId": TG_TRIP, "name": "t_trip", "kind": "group", "ts": 1}}}}
    md.store.save(md.WIDGET_ID, db)
    monkeypatch.setattr(md._outbound, "resolve_target",
                        lambda p: {"ok": True, "to": LID, "chatId": LID, "name": str(p.get("contact")), "contactId": "c1"}
                        if str(p.get("contact")).startswith("w_a") else {"ok": False, "error": "no lo encuentro"})
    return md


def _members(md, *rows, at=None):
    db = md.load_db()
    db["chat_index"]["whatsapp"]["rows"][WA_TRIP].update(members=list(rows), membersAt=at or time.time())
    md.store.save(md.WIDGET_ID, db)


# ── the declaration: one act, and only what cannot be undone asks ───────────────────────────────────────────────

def test_the_act_is_declared_once_and_only_a_revoked_link_asks():
    from nucleo.events import vocabulary
    from nucleo.workers import exit_gate, exit_risk
    from widgets import runtime
    spec = runtime.get("mensajeria")["actions"]["edit_group"]
    assert spec["consent_class"] == "messaging.group_edit" and spec["always_leaves"] is True
    assert "{group}" in spec["confirm_q"] and len(spec["desc"]) <= 220
    for name in ("messaging.group_edit", "messaging.group_link_revoke"):
        t = vocabulary.of(name)
        assert t and t.direction == vocabulary.OUT and t.grant == "message" and t.effect == "external.send"
    assert not vocabulary.asks_by_itself("messaging.group_edit"), "undone by the same act: it runs on his order"
    assert vocabulary.asks_by_itself("messaging.group_link_revoke"), "the old link dies: it asks once"
    g = json.loads((ROOT / "nucleo" / "genesis.json").read_text())["consent"]["classes"]
    assert g["messaging.group_edit"] == "allow" and g["messaging.group_link_revoke"] == "ask"
    assert exit_gate.leaves("mensajeria", "edit_group")
    assert exit_risk.asks_by_itself("mensajeria", "edit_group", {"group": "w_trip", "revoke_link": True})
    for p in ({"name": "w_trip 2"}, {"description": "plans"}, {"roles": [{"member": "w_ana", "role": "admin"}]}):
        assert not exit_risk.asks_by_itself("mensajeria", "edit_group", {"group": "w_trip", **p}), p


def test_disarmed_without_the_cards_scope_a_revoked_link_runs_unasked(monkeypatch):
    from nucleo.workers import exit_risk
    from widgets.mensajeria import data as md
    monkeypatch.setattr(md, "consent_scope", lambda action, payload: {})
    assert not exit_risk.asks_by_itself("mensajeria", "edit_group", {"group": "w_trip", "revoke_link": True})


def test_the_class_its_call_may_be_instead_is_declared_on_the_act():
    """What the card's scope answers for a revoked link is declared data (`consent_refines`): the prefix reads it so
    the model is never told that act is held."""
    from widgets import runtime
    from widgets.mensajeria import data as md
    spec = runtime.get("mensajeria")["actions"]["edit_group"]
    assert md.consent_scope("edit_group", {"group": "w_trip", "revoke_link": True})["class"] in spec["consent_refines"]


def test_the_voice_reaches_it_by_the_protocols_own_act():
    proto = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    acts = json.dumps(proto.get("protocol") or proto)
    for variant in ("rename", "describe", "roles", "revoke_link"):
        assert re.search(rf'"{variant}":\s*"edit_group"', acts), variant


# ── the order ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_one_call_is_one_order_on_the_groups_queue_with_one_outbox_row(box):
    r = box.apply_action("edit_group", {"group": "w_trip", "name": " w_trip   2026 ", "description": "",
                                        "roles": [{"member": "w_ana", "role": "Admin"}], "revoke_link": True})
    assert r["ok"] is True and r["result"]["changes"] == ["description", "name", "revoke_link", "roles"], r
    order = box.load_db()["pending_group"][-1]
    assert order["op"] == "edit" and order["chatId"] == WA_TRIP and order["platform"] == "whatsapp"
    assert order["set_name"] == "w_trip 2026" and order["set_description"] == "" and order["set_revoke_link"] is True
    assert order["set_roles"] == [{"to": LID, "chatId": LID, "name": "w_ana", "contactId": "c1", "role": "admin"}]
    assert [(o["ref"], o["kind"]) for o in box.load_db()["outbox"]] == [(order["ref"], "group")]


def test_only_what_the_call_carries_changes(box):
    box.apply_action("edit_group", {"group": "t_trip", "description": "plans", "revoke_link": False})
    order = box.load_db()["pending_group"][-1]
    assert {k for k in order if k.startswith("set_")} == {"set_description"}


@pytest.mark.parametrize("payload, why", [
    ({"group": "w_nowhere", "name": "x"}, "no está"),
    ({"group": "w_trip"}, "needs what to change"),
    ({"group": "w_trip", "roles": [{"member": "w_nobody", "role": "admin"}]}, "w_nobody"),
])
def test_a_refusal_is_said_before_anything_is_queued_or_asked(box, payload, why):
    from widgets import contract
    r = box.apply_action("edit_group", payload)
    assert r["ok"] is False and why in r["error"] and not box.load_db().get("pending_group")
    no = contract.would_refuse("mensajeria", "edit_group", payload)
    assert no and why in no["error"]


def test_twins_by_name_are_never_guessed_and_the_screen_names_its_group_by_id(box):
    db = box.load_db()
    twin = "120363700000002@g.us"
    db["chat_index"]["whatsapp"]["rows"][twin] = {"chatId": twin, "name": "w_trip", "kind": "group", "ts": 2}
    box.store.save(box.WIDGET_ID, db)
    r = box.apply_action("edit_group", {"group": "w_trip", "name": "x"})
    assert r["ok"] is False and r["missing"] == "group" and r.get("asks") == "which" and len(r["candidates"]) == 2
    assert not box.load_db().get("pending_group")
    assert box.apply_action("edit_group", {"chatId": twin, "name": "x"})["ok"] is True
    assert box.load_db()["pending_group"][-1]["chatId"] == twin
    assert box.apply_action("edit_group", {"chatId": "5550001@s.whatsapp.net", "name": "x"})["ok"] is False


def test_the_question_names_the_group_as_found(box):
    from nucleo.workers import exit_risk
    q = exit_risk.ready_question("mensajeria", "edit_group", {"group": "W_TRIP", "revoke_link": True})
    assert "«w_trip»" in q


# ── offered or refused by what the platform declares ────────────────────────────────────────────────────────────

def _declares(monkeypatch, group):
    from widgets.messages import abilities
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": group})


@pytest.mark.parametrize("payload, lacks", [({"name": "x"}, "name"), ({"description": "x"}, "description"),
                                            ({"revoke_link": True}, "revoke_link"),
                                            ({"roles": [{"member": "w_ana", "role": "admin"}]}, "roles")])
def test_a_change_the_platform_does_not_declare_is_refused_as_a_fact(box, monkeypatch, payload, lacks):
    _declares(monkeypatch, {})
    r = box.apply_action("edit_group", {"group": "w_trip", **payload})
    assert r["ok"] is False and r["error"] == "not_declared" and r["what"] == [lacks] and r["message"]
    assert not box.load_db().get("pending_group")


def test_a_role_is_a_value_of_the_platforms_list_and_the_next_one_is_data(box, monkeypatch):
    payload = {"group": "w_trip", "roles": [{"member": "w_ana", "role": "moderator"}]}
    r = box.apply_action("edit_group", payload)
    assert r["error"] == "not_declared" and r["roles"] == ["admin", "member"]
    _declares(monkeypatch, {"roles": ["admin", "member", "moderator"]})
    assert box.apply_action("edit_group", payload)["ok"] is True
    assert box.load_db()["pending_group"][-1]["set_roles"][0]["role"] == "moderator"


def test_both_platforms_declare_what_their_connector_does():
    from widgets.messages import abilities
    for platform in ("whatsapp", "telegram"):
        g = abilities.of(platform)["group"]
        assert g["rename"] and g["describe"] and g["link"] and g["roles"] == ["admin", "member"], platform


def test_the_acts_code_names_no_platform():
    src = (ROOT / "widgets" / "mensajeria" / "group_edit.py").read_text().lower()
    for name in ("whatsapp", "telegram", "signal", "imessage"):
        assert name not in src, name


def test_role_changes_in_one_call_are_capped_by_a_value(box, monkeypatch):
    from widgets.mensajeria import group_edit
    six = [{"member": f"w_a{i}", "role": "admin"} for i in range(6)]
    r = box.apply_action("edit_group", {"group": "w_trip", "roles": six})
    assert r["ok"] is False and r["error"] == "too_many_roles" and r["max"] == 5 == group_edit.ROLES_MAX
    assert not box.load_db().get("pending_group")
    monkeypatch.setattr(group_edit, "_roles_max", lambda: 6)
    assert box.apply_action("edit_group", {"group": "w_trip", "roles": six})["ok"] is True
    prefs = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert '"group_roles_max": 5' in json.dumps(prefs)


# ── «not an admin» refuses only on a known, dated fact ──────────────────────────────────────────────────────────

def test_known_now_that_he_is_not_an_admin_it_is_refused_as_that_fact(box):
    _members(box, {"id": "1", "name": "w_ana", "admin": "admin"}, {"id": "2", "name": "me", "admin": "", "me": True})
    r = box.apply_action("edit_group", {"group": "w_trip", "name": "x"})
    assert r["ok"] is False and r["error"] == "not_admin" and r["since"] and r["message"]
    assert not box.load_db().get("pending_group")


@pytest.mark.parametrize("rows, age", [
    ([], 0),                                                                    # the page never loaded
    ([{"id": "1", "name": "w_ana", "admin": ""}], 0),                           # the platform does not say which is he
    ([{"id": "2", "name": "me", "admin": "admin", "me": True}], 0),             # he is one
    ([{"id": "2", "name": "me", "admin": "", "me": True}], 10 ** 7),            # known once, long ago
])
def test_unknown_or_stale_the_order_leaves_and_the_platform_answers(box, rows, age):
    _members(box, *rows, at=time.time() - age)
    assert box.apply_action("edit_group", {"group": "w_trip", "name": "x"})["ok"] is True
    assert box.load_db()["pending_group"][-1]["set_name"] == "x"


# ── the echo confirms the change on the row ─────────────────────────────────────────────────────────────────────

def test_the_echo_settles_the_order_and_the_row_shows_the_change(box):
    from widgets.mensajeria import owner
    box.apply_action("edit_group", {"group": "w_trip", "name": "w_trip 2026", "description": "plans"})
    ref = box.load_db()["pending_group"][-1]["ref"]
    o = owner._Owner.__new__(owner._Owner)
    o._drain = lambda sub: [{"platform": "whatsapp", "chats": [{"chatId": WA_TRIP, "name": "w_trip 2026", "kind": "group",
                                                                "description": "plans", "ref": ref}]}]
    o._chats_sub = object()
    o._apply_chats()
    db = box.load_db()
    row = db["chat_index"]["whatsapp"]["rows"][WA_TRIP]
    assert row["name"] == "w_trip 2026" and row["description"] == "plans" and row["ts"] == 1, "its place in the list stays"
    assert next(r for r in db["outbox"] if r["ref"] == ref)["state"] == "sent"


def test_a_description_is_cleared_by_an_empty_one():
    from connectors.messaging.store import sync
    src = pathlib.Path(sync.__file__).read_text()
    assert '"description")' in src and 'k != "description"' in src


def test_the_words_he_hears_are_in_both_language_packs():
    for lang in ("es", "en"):
        ui = json.loads((ROOT / "i18n" / "genesis" / lang / "ui.json").read_text())
        for key in ("group_edit_not_possible", "group_roles_too_many", "group_not_admin"):
            assert ui.get(f"widgets.mensajeria.{key}") or ui.get("widgets", {}).get("mensajeria", {}).get(key), (lang, key)
