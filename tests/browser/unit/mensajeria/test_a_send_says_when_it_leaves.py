"""A message asked for later is asked WITH its time (V2-950 S0, re-cut by V2-953 #6).

His engine, a scheduled WhatsApp asked as «¿Se lo mando?» — a yes to that read as «now». The time is no longer the
card's: a call for later carries `run_at` on its envelope (`nucleo/circuit/later.py`, the task for later), the exit
door hands it to the act's question (`confirm_gate.facts` → `later.said`) and the language pack's line carries the
slot: «¿Se lo mando mañana a las 10:12?». The card itself no longer reads a time: `at` / `in_minutes` are gone from
`send_to` and `send_draft`, and a call that still carries `at` is refused naming it — never sent now.

ES and EN, each with its disarm; and a send that names two people is never sent to one of them in silence: the act
names both before any question and sends nothing; one call per person sends each (`outbound/several.py`).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from i18n import langs
from nucleo.circuit import later
from nucleo.workers import exit_gate
from widgets.mensajeria import data as md  # noqa: F401 — the card first (its actions import it back)
from widgets.mensajeria.actions import send

LANGS = ("es", "en")
WHEN = {"es": " mañana a las 10:12", "en": " tomorrow at 10:12"}


def _tomorrow_at() -> str:
    return (datetime.now() + timedelta(days=1)).replace(hour=10, minute=12, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")


@pytest.fixture
def card(tmp_path, monkeypatch, request):
    lang = request.param
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    from widgets import store
    from widgets.contactos import data as cd
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    cd.apply_action("add_contact", {"name": "Quinn Ferrer Soler", "phone": "600 000 003"})
    cd.apply_action("set_channel", {"contactId": "c1", "platform": "whatsapp", "handle": "+34600000003"})
    return lang


def _ask(payload: dict) -> str:
    return exit_gate.ready_question("mensajeria", "send_to", {"contact": "Quinn Ferrer Soler", "text": "w_on my way",
                                                              **payload})


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_send_now_is_asked_with_no_time(card):
    assert _ask({}) == langs.spec(card).send_ready_confirm.format(who="Quinn Ferrer Soler (WhatsApp)", text="w_on my way",
                                                                  when="")


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_send_for_later_is_asked_with_its_time(card):
    q = _ask({later.RUN_AT: _tomorrow_at()})
    assert q == langs.spec(card).send_ready_confirm.format(who="Quinn Ferrer Soler (WhatsApp)", text="w_on my way",
                                                           when=WHEN[card]), q


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_a_question_without_its_time_is_seen(card, monkeypatch):
    monkeypatch.setattr(later, "said", lambda payload, now=None: "")
    assert WHEN[card] not in _ask({later.RUN_AT: _tomorrow_at()}), "the later test cannot see a question that lost its time"


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_the_card_reads_no_time_of_its_own(card):
    """`at` is no field of the card any more: a call carrying it is refused naming it, before any question — never
    sent now with the time dropped."""
    from widgets import contract
    for action in ("send_to", "send_draft"):
        declared = contract._spec("mensajeria", action).get("payload") or {}
        assert not {"at", "in_minutes"} & set(declared), (action, sorted(declared))
    refused = contract.would_refuse("mensajeria", "send_to", {"contact": "Quinn Ferrer Soler", "text": "w_on my way",
                                                              "at": _tomorrow_at()})
    assert refused and refused.get("field") == "at", refused


TWO = {"es": "Quinn y Rowan", "en": "Quinn and Rowan"}


@pytest.fixture
def two(card):
    from widgets.contactos import data as cd
    cd.apply_action("add_contact", {"name": "Rowan Pike", "phone": "600 000 004"})
    cd.apply_action("set_channel", {"contactId": "c2", "platform": "whatsapp", "handle": "+34600000004"})
    return card


def _to_two(lang: str) -> dict:
    return {"contact": TWO[lang], "text": "w_on my way"}


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_send_that_names_two_people_never_goes_to_one_of_them(two):
    """«Quinn y Rowan» resolved to Quinn by her first name and Rowan was dropped in silence: the act names them BOTH
    and sends nothing, before any question, in his language; one message goes to each, one call per person."""
    from nucleo.request import refusal_line
    from widgets import contract
    refused = contract.would_refuse("mensajeria", "send_to", _to_two(two))
    assert refused and refused["error"].startswith("several_people") and refused["people"] == ["Quinn Ferrer Soler", "Rowan Pike"]
    said = refusal_line.speakable("mensajeria", refused)
    assert "Quinn Ferrer Soler" in said and "Rowan Pike" in said, said
    assert said.startswith({"es": "ese mensaje nombra", "en": "that message names"}[two]), said
    got = send._a_send_to("send_to", _to_two(two))
    assert got["ok"] is False and not (md.load_db().get("outbox") or []), "nothing leaves while he named two people"
    for person in ("Quinn Ferrer Soler", "Rowan Pike"):          # one call per person: each goes, each to its person
        assert send._a_send_to("send_to", {**_to_two(two), "contact": person})["result"]["to"] == person


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_a_second_name_read_as_decoration_is_seen(two, monkeypatch):
    from widgets.messages.outbound import several
    monkeypatch.setattr(several, "others_named", lambda said, hits, d: [])
    got = send._a_send_to("send_to", _to_two(two))
    assert got["ok"] and got["result"]["to"] == "Quinn Ferrer Soler", "the two-people test cannot see Rowan dropped"




def _leave(envelope: dict):
    from types import SimpleNamespace
    from nucleo.circuit import ledger
    # a worker's task has its ledger row: the door reads its decisions there before it asks (2817ea917)
    rec = SimpleNamespace(task_id="t9", uid=ledger.born("t9", "send a message later"), playbook_chosen="message", started=0, depth=0, trace_id="",
                          surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)
    return exit_gate.leave(rec, "widget_data", {"widget_id": "mensajeria", "action": "send_to",
                                                "payload": {"contact": "Quinn Ferrer Soler", "text": "w_on my way"},
                                                **envelope})


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_the_exit_door_asks_with_the_calls_time_and_his_yes_keeps_it(card):
    """The worker's call for later reaches the door with `run_at` on its envelope: the question says when, and the
    call his yes runs still carries it — so his yes parks it (`later.parks`), never sends it now."""
    ex = _leave({later.RUN_AT: _tomorrow_at()})
    assert ex.question and WHEN[card] in ex.question, ex
    assert "Quinn Ferrer Soler" in ex.question and "on my way" in ex.question, "the question names who and what"
    assert (ex.on_yes or ex.payload).get(later.RUN_AT) == _tomorrow_at()
    assert WHEN[card] not in (_leave({}).question or ""), "a send now names no time"
