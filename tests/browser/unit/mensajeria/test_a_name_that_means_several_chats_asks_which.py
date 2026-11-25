"""The messages card resolves a chat's name itself, precisely: a name that IS a chat's opens it, a name that means
several chats asks which (naming them), and nothing is opened for him (plan «widgets-protocolo-y-estado» §4).

Before, the first chat whose name merely CONTAINED the word was opened: «Anabel» could open «Ana López» (her name
inside his word), and «Ana» opened whichever Ana came first. Now a whole chat's name wins over the chats it is part of
(«Tom» is Tom, not Tom Hardy); whole words win over pieces of a word. The same person by mail and by WhatsApp stays
as decided 2026-11-14: the first on screen, and a channel he names picks the other.

Disarms: `_one_named` keeps only the first hit → «Ana» opens a chat instead of asking → red; no whole-name tier →
«Tom» asks between Tom and Tom Hardy → red.
"""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def md(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.mensajeria import data
    now = time.time()
    db = data.load_db()
    people = [("whatsapp", "34600000001@s.whatsapp.net", "Ana López"), ("telegram", "777001", "Anabel"),
              ("whatsapp", "34600000003@s.whatsapp.net", "Tomás Kerr"), ("telegram", "777004", "Tom"),
              ("telegram", "777005", "Ana Ruiz"), ("telegram", "777006", "Luis Kerr"),
              ("whatsapp", "34600000007@s.whatsapp.net", "Tom Hardy")]
    db["items"] = [{"n": i + 1, "platform": p, "chatId": cid, "name": name, "text": "hola", "ts": now - 10 * (i + 1),
                    "messageId": f"m{i}"} for i, (p, cid, name) in enumerate(people)]
    db["threads"] = {f"{p}|{cid}": {"name": name, "msgs": [{"id": f"m{i}", "dir": "in", "who": name, "body": "hola",
                                                             "ts": now - 10 * (i + 1)}]}
                     for i, (p, cid, name) in enumerate(people)}
    data.store.save(data.WIDGET_ID, db)
    return data


@pytest.mark.parametrize("said,opens", [("Anabel", "777001"), ("ana ruiz", "777005"), ("Tom", "777004"),
                                        ("tomas", "34600000003@s.whatsapp.net"), ("el chat de Luis Kerr", "777006")])
def test_a_name_that_is_one_chat_opens_it(md, said, opens):
    out = md.apply_action("open", {"name": said})
    assert out.get("ok") is not False, out.get("error")
    assert str(md.load_db()["active_chat"]["chatId"]) == opens


@pytest.mark.parametrize("said,means", [("Ana", {"Ana López", "Ana Ruiz"}), ("Kerr", {"Tomás Kerr", "Luis Kerr"})])
def test_a_name_that_means_several_asks_which_and_opens_nothing(md, said, means):
    out = md.apply_action("open", {"name": said})
    assert out.get("ok") is False and md.load_db().get("active_chat") is None
    assert {c.split(" (")[0] for c in out["candidates"]} == means
    vetoed = md.answer_action("open", {"name": said})       # the answer said before the owner runs it: the same
    assert vetoed.get("ok") is False and {c.split(" (")[0] for c in vetoed["candidates"]} == means
    peek = md.answer_action("peek", {"name": said})          # reading a chat by name asks the same
    assert peek.get("ok") is False and {c.split(" (")[0] for c in peek["candidates"]} == means
    for refusal in (out, vetoed, peek):                      # each is a question to him: it holds the answer's acts
        assert refusal.get("asks") == "which", refusal


def test_a_name_that_is_no_chat_opens_nothing(md):
    out = md.apply_action("open", {"name": "Zoe"})
    assert out.get("ok") is False and md.load_db().get("active_chat") is None
