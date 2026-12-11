"""«Send it to me» goes to the account the connector is signed into (V2-965).

Live, «mándame a mi propia dirección de correo tres correos» reached a worker that searched the contacts for «mi
propia dirección», found nobody sure and asked which address. His own address is not a contact to guess: it is a
fact of the connected account, which the connector reports with its link state (`platforms[p].own`). `send_to`
declares `to_self`, and the one recipient resolver reads that report — no words are read to decide it.

Varied: the mail account, his own WhatsApp chat, his Telegram Saved Messages, the channel named or not; several
channels report one and none is named → asked which channel; the channel named reports none → refused, never a
contact; a batch of three (`sends`) all to him. Invented addresses only.

Disarm: the store forgets `own` → every case goes red.
"""
from __future__ import annotations

import pytest

from widgets.mensajeria import data as md  # noqa: F401 — the card first (its actions import it back)
from widgets.messages.outbound import targets

MAIL = "operator@example.com"


@pytest.fixture
def linked(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from connectors.messaging import store as msgstore

    def link(platform, own=""):
        msgstore.set_platform_status(platform, "connected", None, None, own=own)
    return link


def _me(**kw) -> dict:
    return targets.resolve_target({"contact": "mí", "text": "hola de prueba", "to_self": "true", **kw})


@pytest.mark.parametrize("platform,own", [("email", MAIL), ("whatsapp", "34600000000@s.whatsapp.net"),
                                          ("telegram", "123456789")])
def test_to_himself_is_the_account_the_channel_is_signed_into(linked, platform, own):
    linked(platform, own)
    for t in (_me(), _me(channel=platform)):
        assert t.get("ok") and t["platform"] == platform and t["to"] == own and t["chatId"] == own, t
        assert t["contactId"] == "" and t.get("self") is True, t


def test_several_accounts_and_no_channel_ask_which_channel(linked):
    linked("email", MAIL)
    linked("telegram", "123456789")
    t = _me()
    assert t.get("ok") is False and "channel" in t["error"], t
    assert _me(channel="email")["to"] == MAIL


def test_a_channel_that_reported_no_account_is_refused_never_a_contact(linked):
    linked("email", MAIL)
    linked("whatsapp")
    t = _me(channel="whatsapp")
    assert t.get("ok") is False and "own account" in t["error"], t


def test_three_mails_to_himself_are_one_batch_to_his_address(linked):
    linked("email", MAIL)
    from widgets.mensajeria.actions.replies import send_parts
    parts, refused = send_parts({"to_self": True, "channel": "email", "contact": "mí",
                                 "sends": [{"text": "hola de prueba", "subject": f"Prueba {n}"}
                                           for n in ("uno", "dos", "tres")]})
    assert refused is None and [t["to"] for t, _p in parts] == [MAIL] * 3, (parts, refused)


def test_disarm_a_store_that_forgets_the_account_is_seen(linked, monkeypatch):
    from connectors.messaging import store as msgstore
    real = msgstore.set_platform_status
    monkeypatch.setattr(msgstore, "set_platform_status", lambda p, s, q=None, d=None, own="": real(p, s, q, d))
    linked("email", MAIL)
    assert _me().get("ok") is False
