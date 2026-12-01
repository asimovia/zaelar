"""A group edit reaches its platform one change per call, and a refusal is a declared reason (V2-955 M5c-1).

The card's `edit` order (a group's name, description, a member's role, its invite link revoked) is applied by each
connector with ONE call of the platform per change. The group's chat row echoed with the order's `ref` is the
receipt; a failure is said once with a DECLARED reason read off the error's class or status, never off a sentence.
Telegram: a basic group and a supergroup take different calls (one mapping), «not modified» already is so, and a
link is never MADE here — revoking reads the existing one, and a group with none has nothing to revoke. The bridge
opens exactly this surface of a group and nothing else. Fake clients, invented people.
"""
from __future__ import annotations

import asyncio
import pathlib
import re

import pytest

from connectors.messaging import ingest

GID = "120363600000020@g.us"
LID = "10000000000001@lid"
BRIDGE = pathlib.Path("connectors/whatsapp/bridge/bridge.js")


class _Inbox:
    def __init__(self, orders):
        self._orders = orders

    def drain(self):
        out, self._orders = self._orders, []
        return out


@pytest.fixture
def heard(monkeypatch):
    out = {"failed": [], "chats": [], "refreshed": []}
    monkeypatch.setattr(ingest, "publish_send_failed",
                        lambda order, reason, code="": out["failed"].append((order["ref"], reason, code)))
    monkeypatch.setattr(ingest, "publish_chats", lambda p, rows, **k: out["chats"].append((p, rows)))
    return out


def _order(platform, cid, **sets):
    return {"platform": platform, "ref": "r1", "op": "edit", "chatId": cid, "name": "w_trip", "members": [],
            **{f"set_{k}": v for k, v in sets.items()}}


# ── WhatsApp ────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def bridge(monkeypatch):
    from connectors.whatsapp import client
    calls = []

    async def update(chat_id, *, subject=None, description=None):
        calls.append(("update", chat_id, subject, description))

    async def revoke(chat_id):
        calls.append(("revoke", chat_id))

    async def participants(chat_id, action, who):
        calls.append((action, chat_id, list(who)))

    monkeypatch.setattr(client, "group_update", update)
    monkeypatch.setattr(client, "group_revoke_invite", revoke)
    monkeypatch.setattr(client, "group_participants", participants)
    return calls


def _wa(monkeypatch, heard, order):
    from connectors.whatsapp import service as wa
    from connectors.whatsapp.service import directory

    async def refresh(cid):
        heard["refreshed"].append(cid)
    monkeypatch.setattr(directory, "_chat_info", refresh)
    monkeypatch.setattr(wa, "_group_inbox", _Inbox([order]))
    asyncio.run(wa._drain_groups())


def test_whatsapp_applies_each_change_as_its_own_call_and_echoes_the_row(monkeypatch, heard, bridge):
    _wa(monkeypatch, heard, _order("whatsapp", GID, name="w_trip 2026", description="", revoke_link=True,
                                   roles=[{"chatId": LID, "name": "w_ana", "role": "admin"},
                                          {"chatId": "", "to": "34600000101", "name": "w_luis", "role": "member"}]))
    assert bridge[:2] == [("update", GID, "w_trip 2026", None), ("update", GID, None, "")]
    assert bridge[2] == ("promote", GID, [LID]) and bridge[3][0] == "demote" and bridge[3][2][0].startswith("34600000101")
    assert bridge[4] == ("revoke", GID) and len(bridge) == 5
    assert heard["failed"] == [] and heard["refreshed"] == [GID]
    assert heard["chats"] == [("whatsapp", [{"chatId": GID, "name": "w_trip 2026", "kind": "group", "ref": "r1",
                                             "description": ""}])]


def test_whatsapp_only_admins_is_a_declared_reason_and_nothing_is_echoed(monkeypatch, heard, bridge):
    from connectors.whatsapp import client

    async def refused(chat_id, **k):
        raise client.BridgeError('POST /group/update → 403: {"error":"not_admin"}', status=403, error="not_admin")
    monkeypatch.setattr(client, "group_update", refused)
    _wa(monkeypatch, heard, _order("whatsapp", GID, name="x"))
    assert heard["chats"] == [] and len(heard["failed"]) == 1
    ref, reason, code = heard["failed"][0]
    assert code == ingest.NOT_ADMIN == "not_admin" and not re.search(r"POST|/group|403|\{", reason)


def test_whatsapp_any_other_failure_carries_no_declared_reason(monkeypatch, heard, bridge):
    from connectors.whatsapp import client

    async def broke(chat_id):
        raise client.BridgeError("POST /group/invite/revoke → 500", status=500, error="timed out")
    monkeypatch.setattr(client, "group_revoke_invite", broke)
    _wa(monkeypatch, heard, _order("whatsapp", GID, revoke_link=True))
    assert heard["failed"] == [("r1", "WhatsApp refused to change the group", "")] and heard["chats"] == []


def test_the_client_posts_one_thing_per_call(monkeypatch):
    from connectors.whatsapp import client
    seen = []

    async def fake(method, path, *, body=None, timeout=15.0):
        seen.append((method, path, body))
        return {}
    monkeypatch.setattr(client, "_request", fake)
    asyncio.run(client.group_update(GID, subject="a"))
    asyncio.run(client.group_update(GID, description=""))
    asyncio.run(client.group_revoke_invite(GID))
    assert seen == [("POST", "/group/update", {"chatId": GID, "subject": "a"}),
                    ("POST", "/group/update", {"chatId": GID, "description": ""}),
                    ("POST", "/group/invite/revoke", {"chatId": GID})]


def test_the_bridge_opens_exactly_this_surface_of_a_group():
    raw = BRIDGE.read_text(encoding="utf-8")
    assert "// ZAELAR-PATCH (group edit, V2-955 M5c)" in raw
    assert "/group/invite/revoke" in pathlib.Path("connectors/whatsapp/bridge/VENDORED_FROM.md").read_text(encoding="utf-8")
    src = re.sub(r"//[^\n]*", "", raw)
    routes = set(re.findall(r"app\.(?:post|get)\('(/group[^']*)'", src))
    assert routes == {"/group", "/group/participants", "/group/update", "/group/invite/revoke", "/group/leave"}, routes
    for closed in ("groupAcceptInvite", "groupGetInviteInfo", "groupAcceptInviteV4", "groupJoinApprovalMode",
                   "groupRequestParticipants", "communityCreate", "groupInviteCode"):
        assert closed not in src, closed                 # join by link, another group's link, communities: not opened
    upd = src[src.index("app.post('/group/update'"):src.index("app.post('/group/invite/revoke'")]
    assert "given !== 1" in upd and "refusedStatus(err) === 403 ? 'not_admin'" in upd
    rev = src[src.index("app.post('/group/invite/revoke'"):src.index("app.post('/group/leave'")]
    assert "sock.groupRevokeInvite(jid)" in rev and "res.json({ id: jid, revoked: true })" in rev, "the new code is not returned"
    part = src[src.index("app.post('/group/participants'"):src.index("function refusedStatus")]
    assert "promote" in part and "demote" in part


# ── Telegram ────────────────────────────────────────────────────────────────────────────────────────────────────

class Chat:                                    # a basic group, by Telegram's own class name
    id = 600000311


class Channel:                                 # a supergroup
    id = 1600000311


class _Invite:
    def __init__(self, link):
        self.link = link


class _Full:
    def __init__(self, link):
        self.full_chat = type("F", (), {"exported_invite": _Invite(link) if link else None})()


class _Tg:
    def __init__(self, entity, link="https://t.me/+w_old", fail=None):
        self.entity, self.link, self.fail, self.calls = entity, link, fail, []

    async def get_input_entity(self, ref):
        return ("peer", ref)

    async def get_entity(self, peer):
        return self.entity

    async def edit_admin(self, group, peer, is_admin):
        self.calls.append(("edit_admin", peer, is_admin))

    async def __call__(self, request):
        name = type(request).__name__
        self.calls.append((name, {k: v for k, v in vars(request).items() if k in ("title", "about", "link", "revoked")}))
        if self.fail and name in self.fail[0]:
            raise type(self.fail[1], (Exception,), {})("the platform's own sentence")
        return _Full(self.link) if name.startswith("GetFull") else None


def _tg(heard, client, order):
    pytest.importorskip("telethon")
    from connectors.telegram import group_edit

    async def refresh(cid):
        heard["refreshed"].append(cid)
    asyncio.run(group_edit.edit(order, client, refresh))
    return [c[0] for c in client.calls]


@pytest.mark.parametrize("entity, title, full", [(Chat(), "EditChatTitleRequest", "GetFullChatRequest"),
                                                 (Channel(), "EditTitleRequest", "GetFullChannelRequest")])
def test_telegram_maps_a_basic_group_and_a_supergroup_to_their_own_calls(heard, entity, title, full):
    cli = _Tg(entity)
    names = _tg(heard, cli, _order("telegram", "-100600000311", name="t_trip 2026", description="plans", revoke_link=True,
                                   roles=[{"chatId": "5550001", "name": "w_ana", "role": "admin"},
                                          {"chatId": "5550002", "name": "w_luis", "role": "member"}]))
    assert names == [title, "EditChatAboutRequest", "edit_admin", "edit_admin", full, "EditExportedChatInviteRequest"]
    assert [c[2] for c in cli.calls if c[0] == "edit_admin"] == [True, False]
    last = cli.calls[-1][1]
    assert (last["link"], last["revoked"]) == ("https://t.me/+w_old", True), "the EXISTING link, read, is the one revoked"
    assert heard["failed"] == [] and heard["refreshed"] == ["-100600000311"]
    assert heard["chats"] == [("telegram", [{"chatId": "-100600000311", "name": "t_trip 2026", "kind": "group",
                                             "ref": "r1", "description": "plans"}])]


def test_telegram_never_makes_a_link_and_a_group_with_none_has_nothing_to_revoke(heard):
    cli = _Tg(Channel(), link="")
    names = _tg(heard, cli, _order("telegram", "-100600000311", revoke_link=True))
    assert names == ["GetFullChannelRequest"] and heard["chats"] == []
    assert [(c, bool(r)) for _ref, r, c in heard["failed"]] == [(ingest.NO_LINK, True)]
    src = pathlib.Path("connectors/telegram/group_edit.py").read_text(encoding="utf-8")
    assert "ExportChatInviteRequest" not in src and "export_chat_invite" not in src, "exporting MAKES a new link"


def test_telegram_not_modified_already_is_so(heard):
    cli = _Tg(Channel(), fail=(("EditTitleRequest",), "ChatNotModifiedError"))
    _tg(heard, cli, _order("telegram", "-100600000311", name="t_trip"))
    assert heard["failed"] == [] and heard["chats"][0][1][0]["ref"] == "r1"


@pytest.mark.parametrize("error, code", [("ChatAdminRequiredError", "not_admin"), ("RightForbiddenError", "not_admin"),
                                         ("FloodWaitError", "")])
def test_telegram_a_refusal_is_read_off_the_errors_class(heard, error, code):
    cli = _Tg(Chat(), fail=(("EditChatTitleRequest",), error))
    _tg(heard, cli, _order("telegram", "-600000311", name="x", description="y"))
    assert heard["chats"] == [] and [c[0] for c in cli.calls] == ["EditChatTitleRequest"], "it stops at the refusal"
    (ref, reason, got), = heard["failed"]
    assert got == code and "sentence" not in reason


def test_the_error_names_read_exist_in_the_library():
    errors = pytest.importorskip("telethon.errors")
    from connectors.telegram import group_edit
    for name in group_edit.NOT_ADMIN + (group_edit.ALREADY,):
        assert hasattr(errors, name), name


def test_the_groups_queue_hands_an_edit_to_its_handler(monkeypatch, heard):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg              # the service first: account_ops imports through it
    from connectors.telegram import account_ops, group_edit
    got = []

    async def edit(order, client, refresh=None):
        got.append((order["op"], refresh is account_ops._chat_info))
    monkeypatch.setattr(group_edit, "edit", edit)
    cli = _Tg(Channel())
    monkeypatch.setattr(tg, "_client", cli)
    monkeypatch.setattr(tg, "_group_inbox", _Inbox([_order("telegram", "-100600000311", name="x")]))
    asyncio.run(account_ops._drain_groups())
    assert got == [("edit", True)] and cli.calls == [], "an edit never falls through to «create a group»"
