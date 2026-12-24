"""A group's Info face, and its invite link treated as a KEY (V2-955 M5c-2).

Info is one more face of the open group (`open {tab: info}`, the same act for the screen and the voice): its
description, what the platform declares can be changed (`can`), and whether HE is an admin as a dated fact — true,
false or not known. The link is read from the platform only when he asks to see it; what comes back waits in memory
and is answered only to his own hand on the screen. The store, the pushed view, the brain's reading, the bus and the
log learn THAT a link exists, never the link. Telegram reads the link that exists and makes one only when there is
none and he asked. A question the screen asks is the act's own. Fake clients, invented people.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import time

import pytest

from connectors.messaging import ingest, link_box
from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card

WA = "120363600000020@g.us"
TG = "-100600000311"
SECRET = "https://t.me/+w_Zq9secretKey"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    monkeypatch.setattr(link_box, "_BOX", {})
    from widgets.mensajeria import data as md
    db = md.load_db()
    db["chat_index"] = {"whatsapp": {"rows": {WA: {"chatId": WA, "name": "w_trip", "kind": "group", "ts": 1,
                                                  "description": "plans"}}},
                        "telegram": {"rows": {TG: {"chatId": TG, "name": "t_trip", "kind": "group", "ts": 1}}}}
    db["active_chat"] = {"platform": "telegram", "chatId": TG, "tab": "chat"}
    md.store.save(md.WIDGET_ID, db)
    md.tmp = tmp_path
    return md


def _row(md, platform=None, cid=None, **fields):
    db = md.load_db()
    a = db["active_chat"]
    row = db["chat_index"][platform or a["platform"]]["rows"][cid or a["chatId"]]
    if fields:
        row.update(fields)
        md.store.save(md.WIDGET_ID, db)
    return row


def _answered(md, **fields):
    """The connector's answer to a link ask, as the store folds it."""
    from connectors.messaging.store import sync
    sync.add_chats("telegram", {"chats": [{"chatId": TG, "kind": "group", "link_at": time.time(), "link_error": "", **fields}]})


# ── the face ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_info_is_a_face_of_the_open_group_with_what_the_platform_declares(box):
    r = box.apply_action("open", {"tab": "info"})
    g = r["group"]
    from widgets.messages import abilities
    assert g["tab"] == "info" and g["can"] == abilities.of("telegram")["group"] and "revoke_link" in g["can"]["admin_only"]
    assert g["me_admin"] is None and g["has_link"] is None and g["link_ready"] is False and "link" not in g
    assert box.load_db()["pending_chats"][-1] == {"platform": "telegram", "chatId": TG}, "who he is in it, asked fresh"
    db = box.load_db()
    db["active_chat"] = {"platform": "whatsapp", "chatId": WA, "tab": "info"}
    box.store.save(box.WIDGET_ID, db)
    assert box.view_data()["group"]["description"] == "plans"


@pytest.mark.parametrize("me, age, want", [({"admin": "admin"}, 0, True), ({"admin": ""}, 0, False),
                                           ({"admin": "admin"}, 10 ** 7, None), (None, 0, None)])
def test_whether_he_is_an_admin_is_a_dated_fact_or_not_known(box, me, age, want):
    rows = [{"id": "1", "name": "w_ana", "admin": "admin"}] + ([{"id": "2", "name": "me", "me": True, **me}] if me else [])
    _row(box, members=rows, membersAt=time.time() - age)
    assert box.view_data()["group"]["me_admin"] is want


def test_the_brain_reads_that_a_link_exists_and_whether_he_is_admin(box):
    from widgets.mensajeria import groups
    _row(box, has_link=True, members=[{"id": "2", "name": "me", "me": True, "admin": ""}], membersAt=time.time())
    said = groups.describe(box.view_data()["group"])
    assert "enlace de invitación" in said and "NO es admin" in said


def test_a_member_of_the_page_is_named_by_its_id_and_no_other_id_is_taken(box):
    _row(box, members=[{"id": "5550001", "name": "w_ana", "handle": "w_ana"}], membersAt=time.time())
    r = box.apply_action("edit_group", {"group": "t_trip", "_chatId": TG, "roles": [{"id": "5550001", "role": "admin"}]})
    assert r["ok"] is True, r
    assert box.load_db()["pending_group"][-1]["set_roles"] == [{"to": "w_ana", "chatId": "5550001", "name": "w_ana",
                                                                "contactId": "", "role": "admin"}]
    no = box.apply_action("edit_group", {"group": "t_trip", "_chatId": TG, "roles": [{"id": "5559999", "role": "admin"}]})
    assert no["ok"] is False and "5559999" in no["error"] and len(box.load_db()["pending_group"]) == 1


def test_the_face_follows_his_last_change_queued_then_done_or_failed_with_its_reason(box):
    from widgets.messages import sent
    assert box.view_data()["group"]["edit"] is None
    ref = box.apply_action("edit_group", {"group": "t_trip", "_chatId": TG, "name": "t_trip 2026"})["result"]["ref"]
    assert box.view_data()["group"]["edit"] == {"ref": ref, "state": "queued", "reason": ""}
    db = box.load_db()
    sent.outbox_settle(db, ref, False, "only the admins of that group can change it")
    box.store.save(box.WIDGET_ID, db)
    assert box.view_data()["group"]["edit"] == {"ref": ref, "state": "failed", "reason": "only the admins of that group can change it"}


# ── the link is asked only when he asks ─────────────────────────────────────────────────────────────────────────

def test_opening_info_never_asks_for_the_link(box):
    box.apply_action("open", {"tab": "info"})
    assert not [o for o in box.load_db()["pending_chats"] if o.get("link")]


def test_asking_to_see_it_queues_one_ask_and_asking_again_writes_nothing(box):
    box.apply_action("open", {"tab": "info"})
    r = box.apply_action("open", {"tab": "info", "link": "show"})
    assert r["group_link"] == {"id": TG, "platform": "telegram", "state": "asking"} and "group" not in r
    asks = [o for o in box.load_db()["pending_chats"] if o.get("link")]
    assert asks == [{"platform": "telegram", "chatId": TG, "link": "show"}]
    files = lambda: {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in pathlib.Path(box.tmp).rglob("*") if f.is_file()}
    before = files()
    assert before, "the store is a file here"
    again = box.apply_action("open", {"tab": "info", "link": "show"})
    assert again["group_link"]["state"] == "asking"
    assert len([o for o in box.load_db()["pending_chats"] if o.get("link")]) == 1
    assert files() == before, "an act that changes nothing writes nothing"


def test_from_another_face_the_voice_lands_on_info_and_asks(box):
    r = box.apply_action("open", {"tab": "info", "link": "show"})
    assert r["group_link"]["state"] == "asking" and r["group"]["tab"] == "info"


def test_the_link_is_answered_to_his_hand_and_to_no_one_else(box):
    from connectors import exit as door
    from widgets.messages.outbound import lane
    box.apply_action("open", {"tab": "info", "link": "show"})
    link_box.put("telegram", TG, SECRET)
    _answered(box, has_link=True)
    mine = box.apply_action("open", {"tab": "info", "link": "show"})["group_link"]
    assert mine["state"] == "ready" and mine["link"] == SECRET and 0 < mine["expires_in"] <= link_box.TTL_S
    token = lane._lane.set(door.WORKER)
    try:
        theirs = box.apply_action("open", {"tab": "info", "link": "show"})["group_link"]
    finally:
        lane._lane.reset(token)
    assert {k: v for k, v in theirs.items() if k != "expires_in"} == {"id": TG, "platform": "telegram", "state": "ready", "on_screen": True}


def test_disarmed_without_the_hand_check_anyone_is_answered_the_link(box, monkeypatch):
    from connectors import exit as door
    from widgets.mensajeria import group_info
    from widgets.messages.outbound import lane
    monkeypatch.setattr(group_info, "_by_hand", lambda: True)
    link_box.put("telegram", TG, SECRET)
    box.apply_action("open", {"tab": "info"})
    token = lane._lane.set(door.WORKER)
    try:
        assert "link" in box.apply_action("open", {"tab": "info", "link": "show"})["group_link"]
    finally:
        lane._lane.reset(token)


def test_the_link_is_in_no_store_no_pushed_view_and_no_reading_of_the_brain(box):
    from widgets.mensajeria import groups
    box.apply_action("open", {"tab": "info", "link": "show"})
    link_box.put("telegram", TG, SECRET)
    _answered(box, has_link=True)
    box.apply_action("open", {"tab": "info", "link": "show"})
    view = box.view_data()
    assert view["group"]["link_ready"] is True and view["group"]["has_link"] is True
    key = SECRET.rsplit("/", 1)[1]
    assert key not in json.dumps(view, default=str) and key not in groups.describe(view["group"])
    assert key not in json.dumps(box.load_db(), default=str)
    for f in pathlib.Path(box.tmp).rglob("*"):
        if f.is_file():
            assert key.encode() not in f.read_bytes(), f.name


@pytest.mark.parametrize("fields, want", [({"has_link": False}, {"state": "none"}),
                                          ({"link_error": "not_admin"}, {"state": "failed", "code": "not_admin"})])
def test_no_link_and_a_refusal_are_said_as_what_they_are(box, fields, want):
    box.apply_action("open", {"tab": "info", "link": "show"})
    _answered(box, **fields)
    got = box.apply_action("open", {"tab": "info", "link": "show"})["group_link"]
    assert {k: got[k] for k in want} == want
    assert len([o for o in box.load_db()["pending_chats"] if o.get("link")]) == 1, "an answer is not asked again"


def test_making_one_is_its_own_ask_and_only_when_he_asks(box):
    box.apply_action("open", {"tab": "info", "link": "show"})
    _answered(box, has_link=False)
    assert box.apply_action("open", {"tab": "info", "link": "create"})["group_link"]["state"] == "asking"
    assert [o["link"] for o in box.load_db()["pending_chats"] if o.get("link")] == ["show", "create"]


def test_a_platform_that_declares_no_link_is_never_asked(box, monkeypatch):
    from widgets.messages import abilities
    monkeypatch.setattr(abilities, "of", lambda platform: {"group": {"rename": True}})
    assert box.apply_action("open", {"tab": "info", "link": "show"})["group_link"]["state"] == "not_declared"
    assert not [o for o in box.load_db().get("pending_chats") or [] if o.get("link")]


def test_a_link_held_is_dropped_after_its_time(monkeypatch):
    monkeypatch.setattr(link_box, "_BOX", {})
    link_box.put("telegram", TG, SECRET)
    assert link_box.get("telegram", TG) == SECRET
    monkeypatch.setattr(link_box, "TTL_S", -1)
    assert link_box.get("telegram", TG) == "" and link_box._BOX == {}


def test_what_the_screen_sends_passes_the_servers_own_contract(box):
    """The server's door refuses an act that leaves when it carries a field it does not declare: the screen names the
    group by its declared field, and pins WHICH by the caller's own key."""
    from widgets import contract
    for act, payload in (("edit_group", {"group": "t_trip", "_chatId": TG, "platform": "telegram", "name": "x"}),
                         ("edit_group", {"group": "t_trip", "_chatId": TG, "platform": "telegram", "roles": [{"id": "1", "role": "admin"}]}),
                         ("edit_group", {"group": "t_trip", "_chatId": TG, "platform": "telegram", "revoke_link": True}),
                         ("leave_group", {"groups": ["t_trip"], "_chatIds": [TG], "platform": "telegram"}),
                         ("open", {"tab": "info", "link": "show"})):
        assert contract.guard("mensajeria", act, payload) is None, (act, contract.guard("mensajeria", act, payload))
    assert contract.guard("mensajeria", "edit_group", {"chatId": TG, "name": "x"})["error"] == "field_unknown"


def test_leaving_from_the_screen_leaves_the_group_in_front_of_him_and_not_its_namesakes(box):
    from widgets.mensajeria.actions import leave
    db = box.load_db()
    twin = "-100600000999"
    db["chat_index"]["telegram"]["rows"][twin] = {"chatId": twin, "name": "t_trip", "kind": "group", "ts": 2}
    box.store.save(box.WIDGET_ID, db)
    by_name, _no = leave.resolve(box.load_db(), {"groups": ["t_trip"]})
    assert len(by_name) == 2, "by name, each group bearing it"
    mine, no = leave.resolve(box.load_db(), {"groups": ["t_trip"], "_chatIds": [TG]})
    assert no is None and [r["chatId"] for r in mine] == [TG]
    assert leave.resolve(box.load_db(), {"groups": ["t_trip"], "_chatIds": ["5550001"]})[1]["ok"] is False


def test_what_the_widget_reports_it_shows_cannot_carry_the_link():
    """The card tells the server what it shows (the state line, the session replay) through DECLARED fields only: a
    face, two tabs, a folder and the open chat's name — none is the link, and the client fills them from the header."""
    man = json.loads((pathlib.Path(__file__).parents[4] / "widgets" / "mensajeria" / "manifest.json").read_text())
    assert set(man["state"]["report"]) == {"thread_open", "screen", "kind", "platform", "folder", "tab"}
    js = (pathlib.Path(__file__).parents[4] / "widgets" / "mensajeria" / "widget.js").read_text()
    assert "ctx.state({thread_open, screen, kind, platform, folder, tab}" in js and "gilnk" not in js
    from widgets.mensajeria import data as md
    link_box.put("telegram", TG, SECRET)
    said = md.facts({"platform": "telegram", "chat": {"platform": "telegram", "chatId": TG}}, {}, {"threads": {}})
    assert "secretKey" not in json.dumps(said)
    link_box.drop("telegram", TG)


# ── the question the screen asks is the act's own ───────────────────────────────────────────────────────────────

def test_the_screen_asks_with_the_acts_own_question(box):
    from widgets import confirm_gate
    r = box.apply_action("open", {"tab": "info", "ask": {"act": "edit_group", "payload": {"group": "t_trip", "_chatId": TG, "revoke_link": True}}})
    q = r["group_ask"]["question"]
    assert q and "«t_trip»" in q and q == confirm_gate.own_question("mensajeria", "edit_group", {"group": "t_trip", "_chatId": TG, "revoke_link": True,
                                                                                                "platform": "telegram"})
    leave = box.apply_action("open", {"tab": "info", "ask": {"act": "leave_group", "payload": {"groups": ["t_trip"]}}})
    assert "«t_trip»" in leave["group_ask"]["question"]
    other = box.apply_action("open", {"tab": "info", "ask": {"act": "send_to", "payload": {"contact": "w_ana", "text": "x"}}})
    assert other["group_ask"] == {"act": "send_to", "question": ""}, "only a group's own acts are asked here"
    assert "group" not in r, "a question is answered alone: the card is not built again"


# ── the connectors ──────────────────────────────────────────────────────────────────────────────────────────────

class Channel:
    id = 1600000311


class _Tg:
    def __init__(self, link="", fail=""):
        self.link, self.fail, self.calls = link, fail, []

    async def get_input_entity(self, ref):
        return ("peer", ref)

    async def get_entity(self, peer):
        return Channel()

    async def __call__(self, request):
        name = type(request).__name__
        self.calls.append(name)
        if self.fail:
            raise type(self.fail, (Exception,), {})(f"the platform's own sentence {SECRET}")
        if name.startswith("GetFull"):
            invite = type("I", (), {"link": self.link})() if self.link else None
            return type("Full", (), {"full_chat": type("F", (), {"exported_invite": invite})()})()
        return type("I", (), {"link": SECRET})()


@pytest.fixture
def wire(monkeypatch):
    """Everything a connector says while it reads a link: bus events and log lines."""
    import bus
    from loguru import logger
    monkeypatch.setattr(link_box, "_BOX", {})
    out = {"events": [], "log": []}
    monkeypatch.setattr(bus, "emit_sync", lambda topic, payload=None, **k: out["events"].append((topic, payload)))
    sink = logger.add(lambda m: out["log"].append(str(m)), level="DEBUG")
    yield out
    logger.remove(sink)


def _read(cli, want="show"):
    pytest.importorskip("telethon")
    from connectors.telegram import group_link
    asyncio.run(group_link.read({"platform": "telegram", "chatId": TG, "link": want}, cli))


def _rows(wire):
    return [c for _t, p in wire["events"] for c in (p or {}).get("chats") or []]


def test_telegram_reads_the_link_that_exists_and_reading_twice_leaves_it_as_it_was(wire):
    cli = _Tg(link=SECRET)
    _read(cli)
    _read(cli)
    assert cli.calls == ["GetFullChannelRequest"] * 2, "nothing is exported: the link is the same after two reads"
    assert link_box.get("telegram", TG) == SECRET
    rows = _rows(wire)
    assert len(rows) == 2 and all(r["has_link"] is True and r["link_error"] == "" and r["link_at"] for r in rows)


def test_telegram_makes_one_only_when_there_is_none_and_he_asked(wire):
    none = _Tg(link="")
    _read(none)
    assert none.calls == ["GetFullChannelRequest"] and _rows(wire)[-1]["has_link"] is False and not link_box.get("telegram", TG)
    _read(none, "create")
    assert none.calls[-2:] == ["GetFullChannelRequest", "ExportChatInviteRequest"] and link_box.get("telegram", TG) == SECRET
    has = _Tg(link="https://t.me/+w_other")
    _read(has, "create")
    assert has.calls == ["GetFullChannelRequest"], "one that exists is never replaced by asking to make one"


def test_disarmed_without_the_create_condition_a_read_would_make_a_link(wire, monkeypatch):
    pytest.importorskip("telethon")
    from connectors.telegram import group_link
    src = pathlib.Path(group_link.__file__).read_text()
    assert 'if not url and order.get("link") == "create":' in src
    exec(compile(src.replace('if not url and order.get("link") == "create":', "if not url:"), "<disarmed>", "exec"),
         ns := {"__name__": "disarmed"})
    cli = _Tg(link="")
    asyncio.run(ns["read"]({"chatId": TG, "link": "show"}, cli))
    assert "ExportChatInviteRequest" in cli.calls


@pytest.mark.parametrize("error, code", [("ChatAdminRequiredError", "not_admin"), ("FloodWaitError", "failed")])
def test_telegram_a_refusal_is_a_declared_reason(wire, error, code):
    _read(_Tg(fail=error))
    assert _rows(wire)[-1]["link_error"] == code and "has_link" not in _rows(wire)[-1]


def test_no_event_and_no_log_line_of_either_connector_carries_the_link(wire, monkeypatch):
    from connectors.whatsapp import client
    from connectors.whatsapp.service import group_edit as wa

    async def code(chat_id):
        return {"id": chat_id, "code": "w_Zq9secretKey"}
    monkeypatch.setattr(client, "group_invite_code", code)
    asyncio.run(wa.link({"platform": "whatsapp", "chatId": WA, "link": "show"}))
    assert link_box.get("whatsapp", WA) == "https://chat.whatsapp.com/w_Zq9secretKey"
    _read(_Tg(link=SECRET))
    _read(_Tg(fail="ChatAdminRequiredError"))
    said = json.dumps(wire["events"], default=str) + "".join(wire["log"])
    assert "secretKey" not in said and len(_rows(wire)) == 3


def test_whatsapp_only_admins_is_a_declared_reason(wire, monkeypatch):
    from connectors.whatsapp import client
    from connectors.whatsapp.service import group_edit as wa

    async def refused(chat_id):
        raise client.BridgeError("GET /group/invite → 403", status=403, error="not_admin")
    monkeypatch.setattr(client, "group_invite_code", refused)
    asyncio.run(wa.link({"platform": "whatsapp", "chatId": WA, "link": "show"}))
    assert _rows(wire)[-1]["link_error"] == "not_admin" and not link_box.get("whatsapp", WA)


def test_ordering_a_revoke_takes_the_link_off_the_screen_at_once(box):
    link_box.put("telegram", TG, SECRET)
    assert box.apply_action("edit_group", {"group": "t_trip", "_chatId": TG, "revoke_link": True})["ok"] is True
    assert link_box.get("telegram", TG) == "" and box.view_data()["group"]["link_ready"] is False


def test_a_revoked_link_leaves_the_holder(monkeypatch):
    from connectors.whatsapp import client
    from connectors.whatsapp.service import group_edit as wa
    monkeypatch.setattr(link_box, "_BOX", {})
    monkeypatch.setattr(ingest, "publish_chats", lambda *a, **k: None)

    async def revoke(chat_id):
        return {}
    monkeypatch.setattr(client, "group_revoke_invite", revoke)
    link_box.put("whatsapp", WA, "https://chat.whatsapp.com/w_old")
    asyncio.run(wa.edit({"platform": "whatsapp", "ref": "r1", "op": "edit", "chatId": WA, "name": "w_trip",
                         "set_revoke_link": True}, lambda p: p))
    assert link_box.get("whatsapp", WA) == ""


def test_the_asks_of_the_chats_queue_reach_the_link_reader(monkeypatch):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg
    from connectors.telegram import account_ops, group_link
    got = []

    async def read(order, client):
        got.append(order["link"])

    class _Inbox:
        def drain(self):
            return [{"platform": "telegram", "chatId": TG, "link": "show"}]
    monkeypatch.setattr(group_link, "read", read)
    monkeypatch.setattr(tg, "_chats_inbox", _Inbox())
    asyncio.run(account_ops._drain_chats())
    assert got == ["show"]
