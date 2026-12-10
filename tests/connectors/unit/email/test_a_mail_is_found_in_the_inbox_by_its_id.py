"""V2-965 P1 — a mail is archived or deleted by its id wherever the card saw it, and a reply by id threads.

Class: a mailbox order addressed by a UID the card stored when it listed the mail. A mail found in the archive, or
listed before the inbox moved, has no live UID — the order reached nothing, or another mail. The connector finds it in
INBOX by its stored UID while it is there, else by its RFC Message-ID (`UID SEARCH HEADER Message-ID`); a mail already
out of INBOX is done. A reply by id with no Message-ID on the order asks the mailbox for it, so it threads.

Varied: the UID still there; the UID gone and the Message-ID found; neither; a `mid:`-keyed archive row.
Disarm: drop the Message-ID search → `test_a_mail_whose_uid_moved_is_found_by_its_message_id` goes red.
"""
from __future__ import annotations

from connectors.email.mailbox import Mailbox


class _Imap:
    def __init__(self, uids=(), by_msgid=None, headers=None):
        self.uids, self.by_msgid, self.headers, self.asked = set(uids), dict(by_msgid or {}), dict(headers or {}), []

    def uid(self, cmd, *args):
        self.asked.append((cmd, args))
        if cmd == "SEARCH" and args[1].startswith("UID "):
            u = args[1][4:]
            return "OK", [u.encode() if u in self.uids else b""]
        if cmd == "SEARCH" and args[1] == "HEADER":
            return "OK", [self.by_msgid.get(args[3].strip('"'), "").encode()]
        if cmd == "FETCH":
            return "OK", [(b"x", self.headers.get(args[0], b""))]
        return "NO", []

    def select(self, *a, **k):
        return "OK", [b"1"]

    def logout(self):
        pass


def test_a_mail_still_in_the_inbox_keeps_its_uid():
    assert Mailbox._uid_in_inbox(_Imap(uids={"41"}), {"messageId": "41", "msgid": "<a@x>"}) == "41"


def test_a_mail_whose_uid_moved_is_found_by_its_message_id():
    im = _Imap(uids=set(), by_msgid={"<a@x>": "77"})
    assert Mailbox._uid_in_inbox(im, {"messageId": "41", "msgid": "<a@x>"}) == "77"
    assert Mailbox._uid_in_inbox(im, {"messageId": "mid:<a@x>"}) == "77"


def test_a_mail_no_longer_in_the_inbox_names_no_uid():
    assert Mailbox._uid_in_inbox(_Imap(), {"messageId": "41", "msgid": "<gone@x>"}) is None
    assert Mailbox._uid_in_inbox(_Imap(), {"messageId": "41"}) is None


def test_a_reply_by_id_reads_the_message_id_it_threads_on(monkeypatch):
    mb = Mailbox.__new__(Mailbox)
    im = _Imap(headers={"41": b"Message-ID: <orig@x>\r\n\r\n"})
    monkeypatch.setattr(Mailbox, "_imap", lambda self: im)
    assert mb.message_id_of("41") == "<orig@x>"
