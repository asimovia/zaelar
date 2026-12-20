"""Telegram answers a group's members a PAGE at a time, with what the page is (V2-955 M5b).

The info screen walked up to 500 participants before answering anything. Now the first answer is one page (the
catalogue's `abilities.members.page`) with the group's total; a later page continues from the rows held; a search is
run by Telegram on its side; a group whose members Telegram does not let him list answers `hidden`, never an empty
list or an error; and fewer rows than asked short of the total is the platform's cap, said with its number.
A supergroup's later page is asked with Telegram's own offset — the fortieth page asks for fifty rows, as the first.
A send Telegram refuses for rights carries the declared reason (`ingest.NO_RIGHTS`), read off the error's class.
Invented people; a fake client, nothing leaves the process.
"""
from __future__ import annotations

import asyncio
import types

import pytest

from connectors.messaging import ingest
from connectors.telegram import service as _service  # noqa: F401 — the package's own import order
from connectors.telegram import account_ops
from connectors.telegram.service import outbound


class _Got(list):
    total = 0


class _Client:
    def __init__(self, n: int, *, broadcast=False, admin=False, refuses=False, listable=None, peer=None):
        self.n, self.asked, self.refuses, self.listable, self.peer = n, [], refuses, listable, peer
        self.entity = types.SimpleNamespace(broadcast=broadcast, creator=admin, admin_rights=None,
                                            default_banned_rights=None, banned_rights=None, left=False, deactivated=False)

    async def get_input_entity(self, cid):
        return self.peer or cid

    async def __call__(self, request):                     # the raw request a supergroup's page is read by
        self.asked.append({"offset": request.offset, "limit": request.limit, "search": request.filter.q})
        ids = [i for i in range(self.n) if not request.filter.q or request.filter.q.lower() in f"orla{i}"]
        page = ids[request.offset:request.offset + request.limit]
        role = lambda i: type("ChannelParticipantCreator" if i == 0 else "ChannelParticipant", (), {"user_id": i})()  # noqa: E731
        return types.SimpleNamespace(count=len(ids), participants=[role(i) for i in page] + [role(10 ** 9)],   # one whose user did not come
                                     users=[types.SimpleNamespace(id=i, phone="", username=f"u{i}", first_name=f"Orla{i}",
                                                                  last_name="Quist", is_self=i == 2) for i in page])

    async def get_entity(self, group):
        return self.entity

    async def get_participants(self, group, limit=None, search=""):
        self.asked.append({"limit": limit, "search": search})
        if self.refuses:
            raise type("ChatAdminRequiredError", (Exception,), {})("only admins")
        rows = [types.SimpleNamespace(id=i, phone="", username=f"u{i}", first_name=f"Orla{i}", last_name="Quist",
                                      is_self=i == 2, participant=types.SimpleNamespace())
                for i in range(self.n) if not search or search.lower() in f"orla{i}"]
        got = _Got(rows[:min(limit, self.listable or limit)])
        got.total = len(rows)
        return got


@pytest.fixture
def answers(monkeypatch):
    out = []
    monkeypatch.setattr(ingest, "publish_chats", lambda platform, chats, **kw: out.append((chats, kw)))
    return out


def _info(monkeypatch, client, ask=None):
    monkeypatch.setattr(account_ops._svc, "_client", client, raising=False)
    asyncio.run(account_ops._chat_info("-1009", ask))


def test_the_first_answer_is_one_page_with_the_groups_total(monkeypatch, answers):
    client = _Client(1240)
    _info(monkeypatch, client)
    chats, kw = answers[-1]
    assert client.asked == [{"limit": account_ops._page(), "search": ""}], "one page asked, never a walk of the group"
    assert len(chats[0]["members"]) == account_ops._page() == 50 and kw["members"] == {"total": 1240}
    assert [m.get("me") for m in chats[0]["members"][:3]] == [None, None, True], "he is marked where Telegram says it"


def test_a_later_page_continues_from_the_rows_held(monkeypatch, answers):
    _info(monkeypatch, _Client(1240), {"offset": 50})
    chats, kw = answers[-1]
    assert [m["id"] for m in chats[0]["members"]][:2] == ["50", "51"] and len(chats[0]["members"]) == 50
    assert kw["members"] == {"offset": 50, "total": 1240}


def test_a_supergroups_later_page_is_asked_from_where_the_last_ended(monkeypatch, answers):
    from telethon.tl.types import InputPeerChannel
    client = _Client(12400, peer=InputPeerChannel(9, 1))
    _info(monkeypatch, client, {"offset": 2000})
    chats, kw = answers[-1]
    assert client.asked == [{"offset": 2000, "limit": 50, "search": ""}], "its own page is asked, never the rows before it again"
    assert [m["id"] for m in chats[0]["members"]] == [str(i) for i in range(2000, 2050)] and kw["members"] == {"offset": 2000, "total": 12400}
    _info(monkeypatch, client)
    first = answers[-1][0][0]["members"]
    assert (first[0]["admin"], first[1]["admin"], first[2].get("me")) == ("owner", "", True), "roles and himself, read off the page"
    _info(monkeypatch, client, {"q": "orla77", "offset": 50})
    assert client.asked[-1] == {"offset": 50, "limit": 50, "search": "orla77"} and answers[-1][1]["members"] == {"q": "orla77", "offset": 50}


def test_a_search_is_run_by_the_platform(monkeypatch, answers):
    client = _Client(1240)
    _info(monkeypatch, client, {"q": "orla77"})
    chats, kw = answers[-1]
    assert client.asked[-1]["search"] == "orla77" and kw["members"] == {"q": "orla77"}
    assert all("Orla77" in m["name"] for m in chats[0]["members"]) and chats[0]["members"]


@pytest.mark.parametrize("client", [_Client(9, broadcast=True), _Client(9, refuses=True)],
                         ids=["a_channel_he_does_not_run", "a_group_that_hides_them"])
def test_members_he_may_not_see_are_said_hidden_never_empty_or_failed(monkeypatch, answers, client):
    _info(monkeypatch, client)
    chats, kw = answers[-1]
    assert kw["members"]["hidden"] is True and not kw.get("error") and chats[0]["members"] == []


def test_a_list_the_platform_cuts_short_says_its_number(monkeypatch, answers):
    _info(monkeypatch, _Client(12400, listable=20))
    assert answers[-1][1]["members"] == {"total": 12400, "cap": 20}


def test_a_send_refused_for_rights_carries_the_declared_reason():
    refused = type("ChatWriteForbiddenError", (Exception,), {})("you can't write in this chat")
    assert outbound._code_of(refused) == ingest.NO_RIGHTS
    assert outbound._code_of(RuntimeError("the peer id is invalid")) == "", "any other failure names no reason"


def test_every_rights_error_named_exists_in_the_installed_library():
    """The reasons are read off Telegram's error CLASSES by name: a library upgrade that renames one goes red here
    instead of silently unlearning that refusal."""
    from telethon import errors
    assert not [n for n in outbound._NO_RIGHTS if not hasattr(errors, n)]


def test_directory_only_marks_a_complete_group_roster_known(monkeypatch):
    from connectors.messaging import contacts_bus
    from connectors.telegram.service import directory
    from types import SimpleNamespace as Row

    events, asked = [], []

    class Client:
        async def __call__(self, request):
            return Row(users=[])

        async def iter_dialogs(self, **kwargs):
            names = ("channel", "denied", "hidden", "limited", "short", "filtered", "full", "unknown", "duplicate", "stale")
            for i, title in enumerate(names):
                entity = Row(title=title, id=i, participants_count=3 if title == "stale" else None)
                yield Row(entity=entity, is_user=False, is_channel=i == 0, is_group=i != 0)

        async def get_participants(self, ent, limit):
            asked.append(ent.title)
            if ent.title == "denied":
                raise PermissionError
            count = {"hidden": 0, "limited": limit, "filtered": 2, "duplicate": 2}.get(ent.title, 1)
            page = _Got(Row(id=i + 1, first_name=f"Member {i}") for i in range(count))
            if ent.title == "filtered":
                page[1].bot = True
            if ent.title == "duplicate":
                page[1].id = page[0].id
            page.total = {"unknown": None, "short": 3}.get(ent.title, count)
            return page

    monkeypatch.setattr(_service, "_contacts_inbox", Row(drain=lambda: [{}]))
    monkeypatch.setattr(_service, "_client", Client())
    monkeypatch.setattr(ingest.bus, "emit_sync", lambda topic, data: events.append(data))
    asyncio.run(directory._drain_contacts())
    groups = contacts_bus._match(events[0], "telegram")["groups"]
    assert "channel" not in asked and len(groups) == 10
    for group in groups:
        assert group["membersKnown"] is (group["name"] == "full"), group["name"]
        if group["name"] in ("short", "filtered", "full"):
            assert len(group["members"]) == 1
