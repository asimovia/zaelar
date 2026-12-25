"""V2-981-T16: an order that a connector turns down before it tries it is answered as failed and told to him, once, and is not kept.

Nothing leaves: the account is made up, and a send that is reached fails the test.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from connectors.email.service import orders as email
from connectors.messaging import ingest
from connectors.telegram.service import outbound as telegram
from connectors.whatsapp.service import outbound as whatsapp

ORDER = {"ref": "r1", "to": "+34600000000", "chatId": "3", "name": "Ana Prueba", "text": "hi"}


@pytest.fixture
def said(monkeypatch):
    failed, told, sent, codes = [], [], [], []

    async def reached(*a, **kw):
        sent.append(a)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda o, reason, code="": (failed.append((o["platform"], o["ref"], reason)), codes.append(code)))
    for mod in (whatsapp, telegram):
        monkeypatch.setattr(mod._svc, "_note", told.append)
        monkeypatch.setattr(mod._svc, "_send", reached)
    monkeypatch.setattr(email, "_tell_the_voice", told.append)
    monkeypatch.setattr(whatsapp._svc, "_account_id", "")
    monkeypatch.setattr(whatsapp._svc, "_held", [])
    monkeypatch.setattr(telegram._svc, "_client", SimpleNamespace(_self_id=9))
    yield SimpleNamespace(failed=failed, told=told, sent=sent, codes=codes)
    assert sent == [] and whatsapp._svc._held == []


def _drain(monkeypatch, mod, slot, order):
    monkeypatch.setattr(mod._svc, slot, SimpleNamespace(drain=lambda: [order]))
    mailbox = SimpleNamespace(address="me@example.invalid")
    what = mod._drain_replies if slot == "_reply_inbox" else mod._drain_sends
    asyncio.run(what(mailbox) if mod is email else what())


@pytest.mark.parametrize("slot", ["_send_inbox", "_reply_inbox"])
@pytest.mark.parametrize("mod, platform, label, order, reason", [
    (whatsapp, "whatsapp", "WhatsApp", {}, "account_unavailable"),
    (telegram, "telegram", "Telegram", {"accountId": "made-up"}, "account_changed"),
    (email, "email", "Email", {"accountId": "made-up"}, "account_changed")])
def test_an_order_with_no_account_to_leave_from(said, monkeypatch, slot, mod, platform, label, order, reason):
    _drain(monkeypatch, mod, slot, {**ORDER, **order})
    assert said.failed == [(platform, "r1", reason)]
    [line] = said.told
    assert "Ana Prueba" in line and label in line and reason not in line


def test_a_reply_whose_message_is_gone(said, monkeypatch):
    account = ingest.account_ref("telegram", 9)
    _drain(monkeypatch, telegram, "_reply_inbox", {**ORDER, "accountId": account, "messageId": "4:7"})
    assert said.failed == [("telegram", "r1", "quoted_message_unavailable")] and len(said.told) == 1 and "Ana Prueba" in said.told[0]


def test_whoever_kept_the_mail_says_it_and_nobody_else(said, monkeypatch):
    _drain(monkeypatch, email, "_send_inbox", {**ORDER, "accountId": "made-up", "mail": b"kept"})
    assert said.failed == [("email", "r1", "account_changed")] and said.told == [] and said.codes == [ingest.OTHER_ACCOUNT]


def test_the_lines_are_in_both_languages():
    from i18n import langs
    for code in ("es", "en"):
        spec = langs.spec(code)
        assert all("{name}" in getattr(spec, k) and "{platform}" in getattr(spec, k) for k in ("send_no_account", "send_no_quote"))
