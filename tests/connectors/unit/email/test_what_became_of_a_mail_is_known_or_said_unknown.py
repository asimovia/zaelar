"""V2-981-T4: a mail that may have left is neither a failure nor a success, and what goes to the bin can come back.

Against a mailbox on this machine (`a_mailbox`), with the connector's own IMAP and SMTP code.
"""
from __future__ import annotations

import asyncio

import pytest

from connectors.email.mailbox.smtp import Uncertain
from connectors.email.service import orders
from connectors.messaging import ingest
from tests.connectors.unit.email.a_mailbox import FOLDERS, ME, ABox, only_here

MAIL = b"From: ana@example.invalid\r\nMessage-ID: %s\r\nSubject: hello\r\n\r\nhi\r\n"


@pytest.fixture()
def box(monkeypatch):
    only_here(monkeypatch)
    boxes = []

    def make(**kw):
        boxes.append(ABox(**kw))
        return boxes[-1]
    yield make
    for b in boxes:
        b.close()


def _send(b, mid):
    return b.mailbox().send_message("ana@example.invalid", "hello", "hi", mid=mid)


def test_a_mail_carries_the_id_that_was_written_down_before_it_left(box):
    b = box()
    mid = b.mailbox().new_message_id()
    assert _send(b, mid) == (True, mid)
    assert b.ids("Sent") == [mid] and b.mailbox().was_sent(mid) is True
    assert b.mailbox().send_reply("ana@example.invalid", "hello", "hi", mid=(two := b.mailbox().new_message_id())) == (True, two) != (True, mid)
    assert b.mailbox().send_message("ana@example.invalid", "", "hi")[1] not in ("", mid, two), "nobody gave one: it makes its own"


@pytest.mark.parametrize("cut, unknown", [("before the text", False), ("refuses who", False), ("refuses the text", False),
                                          ("after the text", True), ("loses the text", True)])
def test_only_a_silence_after_the_text_is_unknown(box, cut, unknown):
    b = box()
    b.cut = cut
    ok, why = _send(b, mid := b.mailbox().new_message_id())
    assert ok is False and why and isinstance(why, Uncertain) is unknown
    assert b.mailbox().was_sent(mid) is (cut == "after the text"), "what is looked for says which of the two it was"
    assert len(b.left) == (cut == "after the text")


def test_not_in_sent_is_not_the_same_as_not_read(box):
    b = box()
    b.keeps_sent = False
    assert _send(b, mid := b.mailbox().new_message_id())[0] and b.mailbox().was_sent(mid) is False
    assert box(folders={"INBOX": ""}).mailbox().was_sent(mid) is None, "it has no Sent folder"
    assert b.mailbox().was_sent('x" OR ALL') is None
    b.close()
    assert b.mailbox().was_sent(mid) is None


@pytest.mark.parametrize("can, copy_stays", [(("MOVE", "UIDPLUS"), False), (("UIDPLUS",), False), ((), True)])
def test_a_mail_comes_back_from_the_bin_and_nothing_else_in_it_is_touched(box, can, copy_stays):
    b = box(can=can)
    b.put("Trash", MAIL % b"<one@x>")
    marked = b.put("Trash", MAIL % b"<two@x>")
    b.folders["Trash"][marked][1].add("\\Deleted")               # another client marked it, and it is still there
    assert b.mailbox().restore("<one@x>") == (True, str(next(iter(b.folders["INBOX"]))))
    assert b.ids("INBOX") == ["<one@x>"]
    assert b.ids("Trash") == (["<one@x>"] if copy_stays else []) + ["<two@x>"]


def test_what_cannot_come_back_says_so(box):
    b = box()
    assert b.mailbox().restore("<one@x>") == (False, "not in the bin")
    b.put("Trash", MAIL % b"<one@x>"), b.put("Trash", MAIL % b"<one@x>")
    assert b.mailbox().restore("<one@x>") == (False, "several in the bin") and not b.ids("INBOX")
    assert box(folders={k: v for k, v in FOLDERS.items() if k != "Trash"}).mailbox().restore("<one@x>") == (False, "no bin")


def test_what_he_puts_in_the_bin_comes_back_the_same(box):
    b = box()
    b.put("INBOX", MAIL % b"<one@x>")
    key = {"msgid": "<one@x>", "messageId": "1", "accountId": ingest.account_ref("email", ME)}
    assert b.mailbox().trash([key])[0] and (b.ids("INBOX"), b.ids("Trash")) == ([], ["<one@x>"])
    assert b.mailbox().restore("<one@x>")[0] and (b.ids("INBOX"), b.ids("Trash")) == (["<one@x>"], [])


@pytest.mark.parametrize("known", [True, False])
def test_an_order_that_brought_its_id_is_told_that_the_end_is_unknown(box, monkeypatch, known):
    b, failed, voice = box(), [], []
    b.cut = "after the text"
    mb = b.mailbox()
    order = {"platform": "email", "to": "ana@example.invalid", "text": "hi", "ref": "r1", **({"mid": mb.new_message_id()} if known else {})}
    monkeypatch.setattr(orders._svc, "_send_inbox", type("Inbox", (), {"drain": staticmethod(lambda: [order])}))
    monkeypatch.setattr(orders.config, "signature_lines", lambda: [])
    monkeypatch.setattr(orders, "_tell_the_voice", voice.append)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda o, why, code="": failed.append((o["ref"], code)))
    asyncio.run(orders._drain_sends(mb))
    assert failed == [("r1", "uncertain" if known else "")] and bool(voice) is not known
    assert len(b.left) == 1, "and it is not tried again"


def test_a_mail_taken_for_some_says_for_whom_it_was_not(box):
    b = box()
    b.unknown = ("bo@example.invalid",)
    ok, mid = b.mailbox().send_reply("ana@example.invalid", "hello", "hi", cc=["bo@example.invalid"])
    assert ok and mid.refused == ("bo@example.invalid",) and orders._taken(mid) == {"messageId": mid, "msgid": mid, "refused": ["bo@example.invalid"]}
    ok, mid = b.mailbox().send_reply("ana@example.invalid", "hello", "hi", cc=["cy@example.invalid"])
    assert ok and mid.refused == () and "refused" not in orders._taken(mid)
    assert b.mailbox().send_message("bo@example.invalid", "hello", "hi")[0] is False, "nobody took it: it did not leave"


def _bytes(b):
    return [text for _, text in b.left]


@pytest.mark.parametrize("reply", ["", "<one@x>"])
def test_a_mail_that_was_kept_leaves_twice_with_the_same_bytes(box, monkeypatch, reply):
    b = box()
    mail, mid = b.mailbox().compose("Ána <ana@example.invalid>", "héllo", "hi\n.\nthere", reply, ["bo@example.invalid"])
    monkeypatch.setattr("connectors.email.mailbox.smtp.formatdate", lambda **_: "another day")
    shown = "ana@example.invalid", ["Bo <BO@example.invalid>"]
    assert b.mailbox().send_kept(mail, *shown) == b.mailbox().send_kept(mail, *shown) == (True, mid)
    assert len(b.left) == 2 and _bytes(b)[0] == _bytes(b)[1] and [to for to, _ in b.left] == [["ana@example.invalid", "bo@example.invalid"]] * 2
    assert _bytes(b)[0].replace(b"\r\n..\r\n", b"\r\n.\r\n") == mail and (b"In-Reply-To: <one@x>" in mail) is bool(reply)


CY = "cy@example.invalid"


@pytest.mark.parametrize("to, cc, why", [(CY, ["bo@example.invalid"], "To"), ("ana@example.invalid", [CY], "Cc"), ("ana@example.invalid", None, "Cc"),
                                         ("ana@example.invalid", ["bo@example.invalid", CY], "Cc"), ("bo@example.invalid", ["ana@example.invalid"], "To")])
def test_a_mail_for_others_than_those_he_was_shown_does_not_leave(box, to, cc, why):
    b = box()
    mail, _ = b.mailbox().compose("ana@example.invalid", "hello", "hi", cc=["bo@example.invalid"])
    assert b.mailbox().send_kept(mail, to, cc) == (False, f"not_as_shown: {why}") and b.left == []


@pytest.mark.parametrize("was, now, why", [(b"From: ", b"From: cy@example.invalid, ", "From"), (b"From: ", b"Bcc: cy@example.invalid\r\nFrom: ", "Cc"),
                                           (b"To: ", b"To: cy@example.invalid\r\nTo: ", "To")])
def test_a_mail_of_another_sender_or_with_somebody_hidden_does_not_leave(box, was, now, why):
    b = box()
    mail, _ = b.mailbox().compose("ana@example.invalid", "hello", "hi")
    assert was in mail and b.mailbox().send_kept(mail.replace(was, now, 1), "ana@example.invalid") == (False, f"not_as_shown: {why}") and b.left == []


def test_a_mail_that_cannot_be_written_says_why_and_nothing_leaves(box):
    b = box()
    assert b.mailbox().compose("", "hello", "hi") == (None, "sin destinatario")
    mail, why = b.mailbox().compose("ana@example.invalid", "hello", "hi", attachments=["/no/such/file"])
    assert mail is None and why and b.left == []


@pytest.mark.parametrize("cut", ["", "refuses the text"])
def test_an_order_that_brings_its_mail_adds_nothing_to_it(box, monkeypatch, cut):
    b, out, failed = box(), [], []
    b.cut = cut
    mb = b.mailbox()
    mail, mid = mb.compose("ana@example.invalid", "hello", "hi")
    order = {"platform": "email", "to": "ana@example.invalid", "text": "hi", "ref": "r1", "mid": mid, "mail": mail}
    monkeypatch.setattr(orders._svc, "_send_inbox", type("Inbox", (), {"drain": staticmethod(lambda: [order])}))
    monkeypatch.setattr(orders.config, "signature_lines", lambda: ["a new signature"])
    monkeypatch.setattr(orders, "_tell_the_voice", lambda text: None)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_msg_out", lambda p, m: out.append(m))
    monkeypatch.setattr(ingest.bus, "emit_sync", lambda topic, m, **_: failed.append(m) if topic == ingest.TOPIC_SEND_FAILED else None)
    asyncio.run(orders._drain_sends(mb))
    if cut:
        assert not b.left and [m["ref"] for m in failed] == ["r1"] and "mail" not in failed[0], "a failure does not carry the mail about"
    else:
        assert _bytes(b) == [mail] and (out[0]["msgid"], out[0]["body"]) == (mid, "hi")


def _key(msgid, uid):
    return {"msgid": msgid, "messageId": str(uid), "accountId": ingest.account_ref("email", ME)}


def test_a_mail_that_came_back_has_another_number_and_can_go_again_by_it(box):
    b = box()
    old = b.put("INBOX", MAIL % b"<one@x>")
    assert b.mailbox().can_come_back([_key("<one@x>", old)]) == [True] and b.mailbox().trash([_key("<one@x>", old)])[0]
    ok, new = b.mailbox().restore("<one@x>")
    assert ok and new != str(old) and int(new) in b.folders["INBOX"]
    assert b.mailbox().can_come_back([_key("<one@x>", new)]) == [True] and b.mailbox().trash([_key("<one@x>", new)])[0]


def test_one_that_came_back_among_others_with_its_id_has_no_number_to_give(box):
    b = box()
    b.put("Trash", MAIL % b"<one@x>"), b.put("INBOX", MAIL % b"<one@x>")
    assert b.mailbox().restore("<one@x>") == (True, "")


def test_it_is_known_before_it_moves_whether_a_mail_can_come_back(box):
    b = box()
    b.put("INBOX", MAIL % b"<one@x>"), b.put("INBOX", MAIL % b"<two@x>"), b.put("Trash", MAIL % b"<two@x>")
    b.put("INBOX", MAIL % b"<three@x>"), b.put("INBOX", MAIL % b"<three@x>"), b.put("INBOX", b"Subject: no id\r\n\r\nhi\r\n")
    keys = [_key("<one@x>", 1), _key("<two@x>", 2), _key("<three@x>", 4), _key("", 6), _key("<gone@x>", 99)]
    before = {name: b.ids(name) for name in FOLDERS}
    assert b.mailbox().can_come_back(keys) == [True, False, False, False, False]
    assert {name: b.ids(name) for name in FOLDERS} == before, "asking moves nothing"


def test_with_no_bin_or_nothing_read_no_mail_can_come_back(box, monkeypatch):
    b = box(folders={k: v for k, v in FOLDERS.items() if k != "Trash"})
    b.put("INBOX", MAIL % b"<one@x>")
    assert b.mailbox().can_come_back([_key("<one@x>", 1)]) == [False]
    b = box()
    b.put("INBOX", MAIL % b"<one@x>")
    del b.folders["Trash"]                          # it is listed, and it does not open
    assert b.mailbox().can_come_back([_key("<one@x>", 1)]) == [False]
    b.close()
    assert b.mailbox().can_come_back([_key("<one@x>", 1)] * 2) == [False, False]


def test_an_order_whose_mail_is_for_somebody_else_is_told_as_not_sent(box, monkeypatch):
    b, failed, said = box(), [], []
    mb = b.mailbox()
    mail, _ = mb.compose("ana@example.invalid", "hello", "hi", cc=[CY])
    order = {"platform": "email", "to": "ana@example.invalid", "text": "hi", "ref": "r1", "mail": mail}
    monkeypatch.setattr(orders._svc, "_send_inbox", type("Inbox", (), {"drain": staticmethod(lambda: [order])}))
    monkeypatch.setattr(orders, "_tell_the_voice", said.append)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda o, why, code="": failed.append((o["ref"], why, code)))
    asyncio.run(orders._drain_sends(mb))
    assert failed == [("r1", "not_as_shown: Cc", "not_written")] and said == [] and b.left == [], "whoever kept the mail says how it ended"


@pytest.mark.parametrize("to", ["añá@example.invalid", "ana@exámple.invalid"])
def test_an_address_outside_ascii_ends_refused(box, monkeypatch, to):
    b, failed, said = box(), [], []
    mb = b.mailbox()
    mail, _ = mb.compose(to, "hello", "hi")
    monkeypatch.setattr(orders._svc, "_send_inbox", type("Inbox", (), {"drain": staticmethod(lambda: [
        {"platform": "email", "to": to, "text": "hi", "ref": "r1", "mid": "<m@x>", "mail": mail}])}))
    monkeypatch.setattr(orders, "_tell_the_voice", said.append)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda o, why, code="", **_: failed.append((o["ref"], code)))
    asyncio.run(orders._drain_sends(mb))
    assert failed == [("r1", "")] and said == [] and b.left == [], "refused, never unknown"


def test_closing_a_queue_that_does_not_close_is_silent():
    inbox = ingest.SendInbox("email")
    inbox._sub = None
    inbox.close()


def test_the_mail_of_an_order_is_not_written_in_the_log_of_events(monkeypatch):
    from bus import log
    seen = []
    monkeypatch.setattr(ingest.bus, "emit_sync", lambda topic, m: seen.append({"topic": topic, "payload": m}))
    ingest.publish_send({"platform": "email", "ref": "r1", "to": "ana@example.invalid", "mail": MAIL})
    [order] = [r for r in seen if r["topic"] == ingest.TOPIC_SEND]
    assert order["payload"]["mail"] == MAIL, "the connector gets it whole"
    assert "Subject" not in log._row(order)[2] and f"{len(MAIL)} bytes" in log._row(order)[2]
