"""V2-965 P1 — a mail is archived or deleted by its id wherever the card saw it, and a reply by id threads.

Class: a mailbox order addressed by a UID the card stored when it listed the mail. A mail found in the archive, or
listed before the inbox moved, has no live UID — the order reached nothing, or another mail. The connector finds it in
INBOX by its verified RFC Message-ID (`UID SEARCH HEADER Message-ID`); a mail already
out of INBOX is done. A reply by id with no Message-ID on the order asks the mailbox for it, so it threads.

Only a search that WORKED and found nothing means «already out of INBOX»: a search that failed, or a key with neither id,
fails that part of the order (its row says k of N), never «done».

Varied: the UID still there; the UID gone and the Message-ID found; neither; a `mid:`-keyed archive row; the server
answering NO, raising, a key with no id; an order of two where one is unread.
Disarm: drop the Message-ID search → `test_a_mail_whose_uid_moved_is_found_by_its_message_id` goes red; read an
`Unlocated` as «already out» in the drain → `test_an_order_with_one_unread_mail_fails_saying_how_many_left` goes red.
"""
from __future__ import annotations

import asyncio

from connectors.email.mailbox import Mailbox
from connectors.email.mailbox.dispose import Unlocated


class _Imap:
    def __init__(self, uids=(), by_msgid=None, headers=None, broken=None):
        self.uids, self.by_msgid, self.headers, self.asked = set(uids), dict(by_msgid or {}), dict(headers or {}), []
        self.broken = broken            # "no": the server answers NO; "raise": the link drops

    def uid(self, cmd, *args):
        self.asked.append((cmd, args))
        if self.broken == "raise":
            raise OSError("w_link dropped")
        if self.broken == "no":
            return "NO", [b""]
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
    assert Mailbox._uid_in_inbox(_Imap(uids={"41"}, by_msgid={"<a@x>": "41"},
                                        headers={"41": b"Message-ID: <a@x>\r\n"}), {"messageId": "41", "msgid": "<a@x>"}) == "41"


def test_a_mail_whose_uid_moved_is_found_by_its_message_id():
    im = _Imap(uids=set(), by_msgid={"<a@x>": "77"}, headers={"77": b"Message-ID: <a@x>\r\n"})
    assert Mailbox._uid_in_inbox(im, {"messageId": "41", "msgid": "<a@x>"}) == "77"
    assert Mailbox._uid_in_inbox(im, {"messageId": "mid:<a@x>"}) == "77"


def test_a_mail_no_longer_in_the_inbox_names_no_uid():
    assert Mailbox._uid_in_inbox(_Imap(), {"messageId": "41", "msgid": "<gone@x>"}) is None
    assert isinstance(Mailbox._uid_in_inbox(_Imap(), {"messageId": "41"}), Unlocated)


def test_a_reply_by_id_reads_the_message_id_it_threads_on(monkeypatch):
    mb = Mailbox.__new__(Mailbox)
    im = _Imap(headers={"41": b"Message-ID: <orig@x>\r\n\r\n"})
    monkeypatch.setattr(Mailbox, "_imap", lambda self: im)
    assert mb.message_id_of("41") == "<orig@x>"


def test_a_search_that_failed_is_never_read_as_already_out():
    for broken in ("no", "raise"):
        got = Mailbox._uid_in_inbox(_Imap(broken=broken), {"messageId": "41", "msgid": "<a@x>"})
        assert isinstance(got, Unlocated) and got, (broken, got)
        got = Mailbox._uid_in_inbox(_Imap(broken=broken), {"messageId": "41"})
        assert isinstance(got, Unlocated), (broken, got)
    assert isinstance(Mailbox._uid_in_inbox(_Imap(), {"messageId": "w_no_uid"}), Unlocated), "nothing names it"


def test_an_order_with_one_unread_mail_fails_saying_how_many_left(monkeypatch):
    from connectors.email import service as svc
    from connectors.email.service import orders
    from connectors.messaging import group_leave, ingest

    class _Inbox:
        def drain(self):
            return [{"messageId": "41", "msgid": "<a@x>", "chatId": "a@x.invalid", "ref": "r1"},
                    {"messageId": "w_no_uid", "chatId": "b@x.invalid", "ref": "r1"}]

    class _Mb:
        def locate(self, keys):
            im = _Imap(by_msgid={"<a@x>": "41"}, headers={"41": b"Message-ID: <a@x>\r\n"})
            return [Mailbox._uid_in_inbox(im, k) for k in keys]

        def dispose_each(self, keys, kind):
            moved.extend(k["messageId"] for k in keys)
            return [(True, "Archive")] * len(keys)
    moved, gone, failed = [], [], []
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(svc, "_archive_inbox", _Inbox())
    monkeypatch.setattr(svc, "_trash_inbox", None)
    monkeypatch.setattr(orders, "_tell_the_voice", lambda *a, **k: None)
    monkeypatch.setattr(group_leave, "publish_chats_gone", lambda plat, chats, ref, **kw: gone.append((chats, ref)))
    monkeypatch.setattr(ingest, "publish_send_failed", lambda d, why: failed.append((d["ref"], why)))
    asyncio.run(orders._drain_disposals(_Mb()))
    assert moved == ["41"] and gone == [(["a@x.invalid"], "r1")], (moved, gone)
    assert [r for r, _w in failed] == ["r1"], "the unread mail fails its part; it is never counted as out"


def test_a_reply_whose_message_id_is_unread_leaves_and_its_receipt_says_unthreaded(monkeypatch):
    """The reply still leaves (it is his order), but never silently outside its thread: a warning, and the echo that
    settles its outbox row carries a note that stays on the row (`sent.outbox_settle` keeps it on a success)."""
    from connectors.email import service as svc
    from connectors.email.service import orders
    from connectors.messaging import ingest
    from widgets.messages import sent

    class _Inbox:
        def drain(self):
            return [{"messageId": "41", "chatId": "a@x.invalid", "to": "a@x.invalid", "text": "w_yes", "ref": "r1"}]

    class _Mb:
        def message_id_of(self, uid):
            return ""                                      # the Message-ID could not be read

        def send_reply(self, to, subject, text, in_reply_to, cc, **k):
            sent_with.append(in_reply_to)
            return True, "ok"

        def mark_seen(self, uids):
            pass
    sent_with, echoes = [], []
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(svc, "_reply_inbox", _Inbox())
    monkeypatch.setattr(orders.config, "signature_lines", lambda: [])
    monkeypatch.setattr(ingest, "publish_msg_out", lambda plat, m: echoes.append(m))
    asyncio.run(orders._drain_replies(_Mb()))
    assert sent_with == [""] and "thread" in echoes[0].get("note", ""), echoes
    db = {"outbox": [{"ref": "r1", "state": "queued", "reason": ""}]}
    assert sent.outbox_settle(db, "r1", True, echoes[0]["note"]) and db["outbox"][0]["reason"] == echoes[0]["note"]


def test_review_scope_disposals_refuse_a_different_account_or_ambiguous_header(monkeypatch):
    from connectors.email import service as svc
    from connectors.email.service import orders
    from connectors.messaging import ingest
    from types import SimpleNamespace
    owner = ingest.account_ref("email", "local")
    key = dict(accountId=owner, messageId="41", msgid="<original>")
    im = _Imap(uids={"41"}, by_msgid={"<original>": "41"}, headers={"41": b"Message-ID: <another>\r\n"})
    assert isinstance(Mailbox._uid_in_inbox(im, key), Unlocated)
    im.by_msgid.clear()
    assert isinstance(Mailbox._uid_in_inbox(im, key), Unlocated)
    im.headers["41"] = b"Message-ID: <original>\r\n"
    im.by_msgid["<original>"] = "41 42"
    assert isinstance(Mailbox._uid_in_inbox(im, key), Unlocated)
    im.by_msgid["<original>"] = "41"
    assert Mailbox._uid_in_inbox(im, key) == "41"
    mb = Mailbox.__new__(Mailbox)
    mb.address = "local"
    moved = []
    monkeypatch.setattr(mb, "_imap", lambda: im)
    monkeypatch.setattr(mb, "_folders", lambda _: [(["\\archive"], "Archive"), (["\\trash"], "Trash")])
    monkeypatch.setattr(mb, "_dispose_uids", lambda im, uids, dest: moved.extend(uids) or {})
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(orders, "_tell_the_voice", lambda *a, **k: None)
    for verb in ("archive", "trash"):
        monkeypatch.setattr(svc, "_" + verb + "_inbox", SimpleNamespace(drain=lambda: [dict(key, accountId="other"), key]))
    asyncio.run(orders._drain_disposals(mb))
    assert moved == ["41", "41"]

    locate = mb.locate

    def replaced(keys):
        im.headers["41"] = b"Message-ID: <original>\r\n"
        result = locate(keys)
        im.headers["41"] = b"Message-ID: <changed>\r\n"
        return result

    monkeypatch.setattr(mb, "locate", replaced)
    asyncio.run(orders._drain_disposals(mb))
    assert moved == ["41", "41"]


def test_a_reused_uid_alone_cannot_authorize_disposal():
    for mid in ("41", "INBOX:41"):
        assert isinstance(Mailbox._uid_in_inbox(_Imap(uids={"41"}), {"messageId": mid}), Unlocated)


def test_partial_move_receipts_follow_the_message(monkeypatch):
    from types import SimpleNamespace
    from connectors.email import service as svc
    from connectors.email.service import orders
    from connectors.messaging import ingest, group_leave

    mb = Mailbox.__new__(Mailbox)
    mb.address = "local"
    owner = ingest.account_ref("email", mb.address)
    keys = [dict(accountId=owner, messageId=u, msgid=f"<{u}@x>", chatId=u, ref="r") for u in ("42", "41")]
    im = _Imap(by_msgid={k["msgid"]: k["messageId"] for k in keys},
               headers={k["messageId"]: f"Message-ID: {k['msgid']}\r\n".encode() for k in keys})
    im.capabilities = ("MOVE",)
    uid = im.uid
    im.uid = lambda cmd, *args: ("OK", []) if cmd == "MOVE" and args[0] == "42" else uid(cmd, *args)
    monkeypatch.setattr(mb, "_imap", lambda: im)
    monkeypatch.setattr(mb, "_folders", lambda _: [(["\\trash"], "Trash")])
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(svc, "_trash_inbox", SimpleNamespace(drain=lambda: keys))
    monkeypatch.setattr(svc, "_archive_inbox", None)
    monkeypatch.setattr(orders, "_tell_the_voice", lambda *a: None)
    receipts = []
    monkeypatch.setattr(group_leave, "publish_chats_gone", lambda p, chats, ref, **kw: receipts.append(chats))
    monkeypatch.setattr(ingest, "publish_send_failed", lambda d, why: receipts.append(d["chatId"]))
    asyncio.run(orders._drain_disposals(mb))
    assert receipts == [["42"], "41"]
