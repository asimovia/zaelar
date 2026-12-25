"""V2-981-T4: a mail archived or deleted by his order goes alone. An EXPUNGE with no number deletes for good every mail marked in the inbox,
also those another mail program had marked. The mailbox is on this machine (`a_mailbox`) and follows the rule of IMAP."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from connectors.email import service
from connectors.email.mailbox import dispose
from connectors.email.service import orders
from connectors.messaging import ingest
from i18n import langs
from tests.connectors.unit.email.a_mailbox import FOLDERS, ME, ABox, only_here

MAIL = b"From: ana@example.invalid\r\nMessage-ID: %s\r\nSubject: hello\r\n\r\nhi\r\n"
GMAIL = {"INBOX": "", "[Gmail]/All Mail": "\\All", "[Gmail]/Trash": "\\Trash"}
#: a server that moves, two that only expunge by number, and one that does neither
SERVERS = [("MOVE", "UIDPLUS"), ("MOVE",), ("UIDPLUS",), ()]


@pytest.fixture()
def box(monkeypatch):
    only_here(monkeypatch)
    boxes = []

    def make(**kw):
        boxes.append(b := ABox(**kw))
        b.his, b.other = b.put("INBOX", MAIL % b"<his@x>"), b.put("INBOX", MAIL % b"<other@x>")
        b.folders["INBOX"][b.other][1].add("\\Deleted")         # another program marked it, and it is still there
        return b
    yield make
    for b in boxes:
        b.close()


def key(b, mid="<his@x>"):
    return {"accountId": ingest.account_ref("email", ME), "messageId": str(b.his), "msgid": mid}


def marked(b):
    return [b.id_of(text) for text, flags in b.folders["INBOX"].values() if "\\Deleted" in flags]


@pytest.mark.parametrize("folders, kind, to", [(FOLDERS, "archive", "Archive"), (FOLDERS, "trash", "Trash"), (GMAIL, "archive", ""), (GMAIL, "trash", "[Gmail]/Trash")])
@pytest.mark.parametrize("can", SERVERS)
def test_only_his_goes_and_the_one_marked_by_another_program_stays(box, folders, kind, to, can):
    b = box(folders=folders, can=can)
    goes = "UIDPLUS" in can or "MOVE" in can and to
    [(ok, why)] = b.mailbox().dispose_each([key(b)], kind)
    assert ok is bool(goes) and (ok or why == dispose.CANNOT_MOVE)
    assert b.ids("INBOX") == ([] if goes else ["<his@x>"]) + ["<other@x>"] and marked(b) == ["<other@x>"]
    if to:
        assert b.ids(to) == (["<his@x>"] if goes else []), "nothing is copied where it cannot be taken out"


def test_with_no_bin_nothing_is_deleted(box):
    b = box(folders={"INBOX": "", "Archive": "\\Archive"})
    assert b.mailbox().dispose_each([key(b)], "trash") == [(False, dispose.NO_BIN)]
    assert b.ids("INBOX") == ["<his@x>", "<other@x>"] and marked(b) == ["<other@x>"]


@pytest.mark.parametrize("wrong", ["refused", "the line dies"])
def test_one_that_could_not_go_is_not_left_marked(box, wrong):
    b = box(can=("UIDPLUS",))
    b.refuses, b.drops = ({"UID EXPUNGE"}, []) if wrong == "refused" else (set(), ["UID EXPUNGE"])
    assert b.mailbox().dispose_each([key(b)], "archive") == [(False, "no pude archivar")]
    assert b.ids("INBOX") == ["<his@x>", "<other@x>"] and marked(b) == ["<other@x>"]


def test_one_that_went_as_the_line_died_is_not_told_as_kept(box):
    b = box(can=("UIDPLUS",))
    b.drops = ["after UID EXPUNGE"]
    assert b.mailbox().dispose_each([key(b)], "trash") == [(True, "Trash")]
    assert b.ids("INBOX") == ["<other@x>"] and b.ids("Trash") == ["<his@x>"]


def test_one_left_marked_is_said_so(box, monkeypatch):
    b = box(can=("UIDPLUS",))
    b.drops = ["UID EXPUNGE"]
    mb = b.mailbox()
    monkeypatch.setattr(mb, "_imap", mb._login)
    monkeypatch.setattr(mb, "_login", lambda: (_ for _ in ()).throw(OSError("away")))
    assert mb.dispose_each([key(b)], "trash") == [(False, dispose.LEFT_MARKED)] and marked(b) == ["<his@x>", "<other@x>"]


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("folders, can, line", [(FOLDERS, (), "mail_cannot_move"), ({"INBOX": ""}, SERVERS[0], "mail_no_bin")])
def test_he_hears_why_it_stayed_in_his_language(box, monkeypatch, lang, folders, can, line):
    b, heard, failed = box(folders=folders, can=can), [], []
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_send_failed", lambda order, why: failed.append(why))
    monkeypatch.setattr(service, "_trash_inbox", SimpleNamespace(drain=lambda: [{**key(b), "ref": "r"}]))
    monkeypatch.setattr(service, "_archive_inbox", None)
    monkeypatch.setattr(orders, "_tell_the_voice", heard.append)
    asyncio.run(orders._drain_disposals(b.mailbox()))
    assert heard == failed == [getattr(langs.spec(lang), line)] and len(heard[0]) > 40
