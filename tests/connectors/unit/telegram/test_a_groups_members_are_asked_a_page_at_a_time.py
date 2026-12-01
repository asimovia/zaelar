"""Telegram answers a group's members a PAGE at a time, with what the page is (V2-955 M5b).

The info screen walked up to 500 participants before answering anything. Now the first answer is one page (the
catalogue's `abilities.members.page`) with the group's total; a later page continues from the rows held; a search is
run by Telegram on its side; a group whose members Telegram does not let him list answers `hidden`, never an empty
list or an error; and fewer rows than asked short of the total is the platform's cap, said with its number.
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
    def __init__(self, n: int, *, broadcast=False, admin=False, refuses=False, listable=None):
        self.n, self.asked, self.refuses, self.listable = n, [], refuses, listable
        self.entity = types.SimpleNamespace(broadcast=broadcast, creator=admin, admin_rights=None,
                                            default_banned_rights=None, banned_rights=None, left=False, deactivated=False)

    async def get_input_entity(self, cid):
        return cid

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
