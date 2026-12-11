"""A mail he sent to HIMSELF is mail for him, not the echo of one he sent (V2-965 live test).

Live (v3.224): «send me three mails» left as three mails to his own address; Gmail filed them in his INBOX (labels
Inbox + Sent). The next errand — «reply to them and archive them» — found none: inbox after a forced fetch, by
subject, by sender, the whole archive. The parser drops a mail FROM his own address as the echo of one he sent to a
list or an alias he is on (full13 E3), and read the sender alone. Whether it is an echo is a fact of the mail: an echo
is addressed to somebody else; a mail to himself names his address in To/Cc. Now that one is kept.

Varied: to himself in To (kept), in Cc (kept), his own mail to a list he is on (dropped, as before), a robot's mail
to him (dropped, as before). Invented addresses only.

Disarm: read the sender alone again → the first two cases are red.
"""
from __future__ import annotations

import pytest

from connectors.email import mailbox as mb

ME = "operator@example.com"


@pytest.fixture(autouse=True)
def account(monkeypatch):
    from connectors.email import config
    monkeypatch.setattr(config, "address", lambda: ME)


def _raw(frm: str, to: str, cc: str = "", subject: str = "Prueba uno") -> bytes:
    head = f"From: Op <{frm}>\r\nTo: {to}\r\n" + (f"Cc: {cc}\r\n" if cc else "")
    return (head + f"Subject: {subject}\r\nMessage-ID: <m1@example.com>\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n\r\nw_body\r\n").encode()


@pytest.mark.parametrize("to,cc", [(ME, ""), ("friend@example.org", ME)], ids=["to", "cc"])
def test_a_mail_he_addressed_to_himself_is_kept(to, cc):
    p = mb.parse_message("7", _raw(ME, to, cc))
    assert p is not None and p["subject"] == "Prueba uno" and p["chatId"] == ME, p


def test_his_own_mail_to_a_list_he_is_on_is_still_an_echo():
    assert mb.parse_message("8", _raw(ME, "team-list@example.org")) is None


def test_a_robot_to_him_is_still_dropped():
    assert mb.parse_message("9", _raw("no-reply@example.net", ME)) is None
