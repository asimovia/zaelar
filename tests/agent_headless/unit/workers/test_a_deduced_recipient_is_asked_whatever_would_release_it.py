"""A recipient known only by deduction is asked at the exit door, whatever would release the act (INI-084 E1).

`find_contact` answers `match: "deduced"` when no row of his contacts carries his word and only his memory points at
somebody — but that was a label and two playbook sentences the model reads: with his rule «send without asking», a
worker that ignored the label sent to the person his memory guessed and no code stopped it (Advisor on #583, E1).

Now `find_contact`, called for a task, notes on the task row HOW it resolved each person (`send_contact.keep`, slot
`resolved`: `deduced` or `door`), and the exit door reads it for every act that leaves (`exit_gate.gate`): a recipient
this task only deduced is ASKED, naming her — before his `allow` rule, a cited sentence or a harmless type can release
it. His yes to that question runs the call (`on_yes`). A person a row carries by his word passes as before.

Varied: ES and EN, a relation and a description, two acts that leave (a message `mensajeria:send_to`, an invitation
`agenda:invite`), the row's copy after a restart, a recipient written by her contact's name or by her id.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from nucleo.request import send_contact
from nucleo.workers import exit_gate

#: (his word, what his memory says, the contact it stamps) — a relation and a description, ES and EN
DEDUCED = {
    "es": [("mi hermana", "Marta es su hermana.", "Marta Ruiz"),
           ("la del curso de cerámica", "Conoció a Inés Coll en el curso de cerámica.", "Inés Coll")],
    "en": [("my sister", "Marta is his sister.", "Marta Ruiz"),
           ("the woman from the pottery course", "He met Ines Coll at the pottery course.", "Ines Coll")],
}
def _invite(who: str) -> dict:
    """An invitation to the dinner in the (isolated) agenda, named by its id (V2-965)."""
    from widgets import store
    from widgets.agenda import data as ag
    db = ag.load_db()
    if not any(m.get("meetingId") == "m_cena" for m in db.get("meetings") or []):
        db.setdefault("meetings", []).append({"meetingId": "m_cena", "title": "w_Cena", "date": "2099-01-05",
                                              "startTime": "21:00"})
        store.save(ag.WIDGET_ID, db)
    return {"who": who, "meetingId": "m_cena"}


ACTS = {"mensajeria": ("send_to", lambda who: {"contact": who, "text": "w_llego tarde", "platform": "whatsapp"}),
        "agenda": ("invite", _invite)}


@pytest.fixture
def world(tmp_path, monkeypatch, live_worker_row):
    from memory import db as _db
    from nucleo import consent, his_words, untrusted
    from nucleo.workers.prompts import playbook
    from widgets import contract, store
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets"))
    monkeypatch.setattr(store, "_last_hash", {})
    monkeypatch.setattr(consent, "_overrides_path", lambda: tmp_path / "consent.json")
    _db.reset_db()
    _db.get_db()
    consent._reset_for_tests()
    monkeypatch.setattr(playbook, "checkpoint_one", lambda rec: "")
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    monkeypatch.setattr(exit_gate, "his_rule", lambda cls: "allow")          # HIS rule: send without asking
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a, **k: False)
    untrusted.reset()
    his_words.reset()
    yield SimpleNamespace(rec=lambda tid: live_worker_row(SimpleNamespace(
        task_id=tid, playbook_chosen="message", uid=tid, started=time.time(), depth=0, trace_id="", surface="",
        sheet="", mandate={}, reading=None, heard=[], own_words=True)))
    consent._reset_for_tests()
    untrusted.reset()
    his_words.reset()
    _db.reset_db()


PHONE, MAIL, CHAT = "611 204 377", "w_marta@example.com", "w_tg_chat_77"


def _book(name: str, phone: str = "", email: str = "", chat: str = "") -> str:
    from widgets.contactos import data as card
    row = {"name": name, "kind": "person", **({"phone": phone} if phone else {}), **({"email": email} if email else {}),
           **({"channels": [{"platform": "telegram", "chatId": chat}]} if chat else {})}
    return card.apply_action("add_contact", row)["result"]["contact"]["id"]


def _remembers(text: str, cid: str) -> None:
    """A pill as the distiller writes it: path llm, his voice as source, stamped with the one contact it names."""
    from memory import writer
    writer.insert_memory(text, kind="fact", level="long", meta={"source": "voice", "path": "llm", "contact_id": cid})


def _leave(rec, wid: str, who: str):
    act, payload = ACTS[wid]
    return exit_gate.leave(rec, "widget_data", {"widget_id": wid, "action": act, "payload": payload(who)})


@pytest.mark.parametrize("wid", sorted(ACTS))
@pytest.mark.parametrize("lang", sorted(DEDUCED))
@pytest.mark.parametrize("n", [0, 1], ids=["relation", "description"])
def test_a_worker_ignoring_the_deduced_label_is_asked_naming_her(world, monkeypatch, lang, n, wid):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    word, says, name = DEDUCED[lang][n]
    cid = _book(name)
    _remembers(says, cid)
    rec = world.rec(f"e1-{lang}-{n}-{wid}")
    got = send_contact.find_contact(word)
    assert got["result"].get("match") == "deduced", got
    send_contact.keep(rec, got)                    # what the bridge does with every `find_contact` of a task
    ex = _leave(rec, wid, name)                    # the worker ignores the label and acts on her
    assert ex.verdict == "ask", ex
    assert name.split()[0] in ex.question and "deduced" in ex.why, ex
    assert ex.on_yes and not ex.released, "his yes to this question is what runs the call"


@pytest.mark.parametrize("wid", sorted(ACTS))
def test_a_recipient_written_by_her_id_is_asked_too(world, wid):
    cid = _book("Marta Ruiz")
    _remembers("Marta es su hermana.", cid)
    rec = world.rec(f"e1-id-{wid}")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    act, payload = ACTS[wid]
    assert send_contact.deduced_among(rec, wid, act, payload(cid)) == [cid], "by her contact id"


@pytest.mark.parametrize("wid", sorted(ACTS))
@pytest.mark.parametrize("lang", sorted(DEDUCED))
def test_a_person_found_by_his_word_is_released_by_his_rule(world, monkeypatch, lang, wid):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    _book("Odile Varga")
    rec = world.rec(f"e1-door-{lang}-{wid}")
    got = send_contact.find_contact("Odile Varga")
    assert got["result"].get("match") != "deduced", got
    send_contact.keep(rec, got)
    ex = _leave(rec, wid, "Odile Varga")
    assert ex.verdict == "released", ex


def test_the_task_row_is_the_one_copy(world):
    cid = _book("Marta Ruiz")
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-row")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    from nucleo.circuit import ledger
    assert ledger.store().artifact_get(rec.uid, send_contact.SLOT) == {cid: {"how": "deduced", "word": "mi hermana",
                                                                         "name": "Marta Ruiz", "of": 1}}
    assert _leave(rec, "mensajeria", "Marta Ruiz").verdict == "ask"


def test_missing_task_cannot_release_an_address_under_a_standing_rule(world):
    _book("Odile Varga")
    rec = world.rec("row-present")
    rec.uid = "missing-row"
    assert _leave(rec, "mensajeria", "Odile Varga").verdict == "refused"


def test_his_word_found_later_settles_her(world):
    from widgets.contactos import data as card
    cid = _book("Marta Ruiz")
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-later")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    card.apply_action("set_alias", {"contactId": cid, "alias": "mi hermana"})     # he named her so himself
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))               # the SAME word, now on her row
    assert _leave(rec, "mensajeria", "Marta Ruiz").verdict == "released"


@pytest.mark.parametrize("lang", sorted(DEDUCED))
def test_a_lookup_by_the_name_the_deduction_handed_out_does_not_lift_it(world, monkeypatch, lang):
    """N1: `deduced` brings no channel, so the worker's natural next step is `find_contact` by the name the guess gave
    — `one`, by a row. That name came from the guess: she is still deduced and the act still asks."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    word, says, name = DEDUCED[lang][0]
    cid = _book(name, PHONE)
    _remembers(says, cid)
    rec = world.rec(f"e1-n1-{lang}")
    send_contact.keep(rec, send_contact.find_contact(word))
    again = send_contact.find_contact(name)
    assert again["result"].get("match") != "deduced", again
    send_contact.keep(rec, again)
    ex = _leave(rec, "mensajeria", name)
    assert ex.verdict == "ask" and "deduced" in ex.why, ex


def test_disarm_a_door_answer_that_lifts_any_deduction_sends_to_the_guess(world, monkeypatch):
    monkeypatch.setattr(send_contact, "_lifts", lambda *a: True)      # any later answer lifts it: the old «later wins»
    cid = _book("Marta Ruiz", PHONE)
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-n1-disarm")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    send_contact.keep(rec, send_contact.find_contact("Marta Ruiz"))
    assert _leave(rec, "mensajeria", "Marta Ruiz").verdict == "released", "the N1 test cannot see the hole"


@pytest.mark.parametrize("lang", sorted(DEDUCED))
def test_a_worker_renaming_her_row_with_his_word_does_not_lift_it(world, monkeypatch, lang):
    """R1: the worker writes his word as her NAME (`update_contact`): the same lookup now finds her by name, not by
    an alias he set — still a guess the worker wrote. Only his yes or his own alias lifts it."""
    from widgets.contactos import data as card
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    word, says, name = DEDUCED[lang][0]
    cid = _book(name, PHONE)
    _remembers(says, cid)
    rec = world.rec(f"e1-r1-{lang}")
    send_contact.keep(rec, send_contact.find_contact(word))
    card.apply_action("update_contact", {"contactId": cid, "name": word})
    again = send_contact.find_contact(word)
    assert again["result"].get("match") == "one" and again["result"]["people"][0]["by"] != "alias", again
    send_contact.keep(rec, again)
    assert _leave(rec, "mensajeria", word).verdict == "ask"


def test_disarm_a_name_the_worker_wrote_lifts_the_guess(world, monkeypatch):
    from widgets.contactos import data as card
    monkeypatch.setattr(send_contact, "_lifts", lambda was, how, row, word: was.get("word") == word)   # the N1 rule
    cid = _book("Marta Ruiz", PHONE)
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-r1-disarm")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    card.apply_action("update_contact", {"contactId": cid, "name": "mi hermana"})
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    assert _leave(rec, "mensajeria", "mi hermana").verdict == "released", "the R1 test cannot see the hole"


@pytest.mark.parametrize("names, match", [(["Marta Ruiz", "Marta Gil"], "several"), (["Marta Ruiz"], "partial")])
def test_several_and_partial_are_kept_as_the_match_they_are(world, names, match):
    """R4: a «which?» answer is not a person resolved by a door."""
    ids = [_book(n) for n in names]
    rec = world.rec(f"e1-r4-{match}")
    got = send_contact.find_contact("Marta" if match == "several" else "Marta Pons")
    assert got["result"].get("match") == match, got
    send_contact.keep(rec, got)
    assert {v["how"] for k, v in send_contact.resolved(rec).items() if k in ids} == {match}


@pytest.mark.parametrize("wid", sorted(ACTS))
@pytest.mark.parametrize("lang", sorted(DEDUCED))
def test_his_yes_writes_said_and_a_second_act_does_not_ask_again(world, monkeypatch, lang, wid):
    """N2: his yes to the question that named her (the retained call it held) is `said` on the task."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    word, says, name = DEDUCED[lang][0]
    cid = _book(name, PHONE, MAIL)
    _remembers(says, cid)
    rec = world.rec(f"e1-n2-{lang}-{wid}")
    send_contact.keep(rec, send_contact.find_contact(word))
    act, payload = ACTS[wid]
    call = {"widget_id": wid, "action": act, "payload": payload(name)}
    assert exit_gate.leave(rec, "widget_data", call).verdict == "ask"
    send_contact.said(rec, call)
    assert send_contact.resolved(rec)[cid]["how"] == "said"
    send_contact.keep(rec, send_contact.find_contact(word))           # a later deduction never lowers his yes
    assert _leave(rec, wid, name).verdict == "released"


def test_his_yes_on_the_retained_path_writes_said(world, monkeypatch):
    import asyncio

    from nucleo.cli import worker_api_retained
    cid = _book("Marta Ruiz", PHONE)
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-n2-retained")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    call = {"widget_id": "mensajeria", "action": "send_to", "payload": ACTS["mensajeria"][1]("Marta Ruiz")}

    async def ran(action, payload, r):
        return {"ok": False, "error": "w_not sent in the test"}
    monkeypatch.setattr(worker_api_retained._m, "_exec_allow", ran)
    asyncio.run(worker_api_retained._run_retained({"uid": rec.uid, "retained": {"action": "widget_data",
                                                                                  "payload": call}}, rec))
    assert send_contact.resolved(rec)[cid]["how"] == "said"


@pytest.mark.parametrize("wid, who, channel", [("mensajeria", CHAT, "telegram"), ("mensajeria", PHONE, "whatsapp"),
                                               ("mensajeria", "+34 611 204 377", "whatsapp"), ("agenda", MAIL, "")])
@pytest.mark.parametrize("lang", sorted(DEDUCED))
def test_a_recipient_written_by_her_conversation_number_or_address_is_asked(world, monkeypatch, lang, wid, who, channel):
    """N3: a recipient need not be written by her name. Her number or address is the one person `subject_id` means; a
    chat id is no name at all and is mapped by the conversation her row holds (`find_by_channel`)."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    word, says, name = DEDUCED[lang][0]
    cid = _book(name, PHONE, MAIL, CHAT)
    _remembers(says, cid)
    rec = world.rec(f"e1-n3-{lang}-{wid}-{len(who)}")
    send_contact.keep(rec, send_contact.find_contact(word))
    act, payload = ACTS[wid]
    call = {**payload(who), **({"platform": channel} if channel else {})}
    assert send_contact.deduced_among(rec, wid, act, call, channel) == [cid]
    assert exit_gate.leave(rec, "widget_data", {"widget_id": wid, "action": act, "payload": call}).verdict == "ask"


def test_disarm_a_mapping_without_her_conversation_lets_a_chat_id_through(world, monkeypatch):
    from widgets import directory
    cid = _book("Marta Ruiz", chat=CHAT)
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-n3-disarm")
    send_contact.keep(rec, send_contact.find_contact("mi hermana"))
    monkeypatch.setattr(directory, "find_by_channel", lambda p, c: None)
    call = {"widget_id": "mensajeria", "action": "send_to",
            "payload": {"contact": CHAT, "text": "w_hola", "platform": "telegram"}}
    assert exit_gate.leave(rec, "widget_data", call).verdict == "released", "the N3 test cannot see the hole"


def test_the_bridge_notes_every_find_contact_of_a_task(world):
    """The worker's bridge (`worker_api._one_act`) keeps it: no worker can skip the note by what it writes."""
    import asyncio

    from nucleo.cli import worker_api
    cid = _book("Marta Ruiz")
    _remembers("Marta es su hermana.", cid)
    rec = world.rec("e1-bridge")
    got = asyncio.run(worker_api._one_act(rec, "find_contact", {"name": "mi hermana"}))
    assert got["result"]["match"] == "deduced", got
    assert send_contact.resolved(rec) == {cid: {"how": "deduced", "word": "mi hermana", "name": "Marta Ruiz", "of": 1}}
