"""A message asked for later is asked WITH its time, and leaves then (V2-950 S0).

His engine, a scheduled WhatsApp: `send_to` declared no time, so «mándale mañana a las 10:12…» could only be asked as
«¿Se lo mando?» — a yes to that reads as «now». Now `send_to` declares `at` / `in_minutes` as `send_draft` does
(`held.when`, the one reader), the card hands its question the WHEN (`confirm_values`, the same hook that names who
and by which channel) and the language pack's line carries the slot: «¿Se lo mando mañana a las 10:12?».

Three sends, ES and EN, each with its disarm: one now (no time in the question), one for later (the time in the
question and on the queued send), and one that names two people — never sent to one of them in silence: the act names
both before any question and sends nothing; one call per person sends each (`outbound/several.py`).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from i18n import langs
from nucleo.workers import exit_gate
from widgets.mensajeria import data as md  # noqa: F401 — the card first (its actions import it back)
from widgets.mensajeria import held
from widgets.mensajeria.actions import send

LANGS = ("es", "en")
WHEN = {"es": " mañana a las 10:12", "en": " tomorrow at 10:12"}


def _tomorrow_at() -> str:
    return (datetime.now() + timedelta(days=1)).replace(hour=10, minute=12, second=0, microsecond=0).isoformat()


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
def test_disarm_a_when_that_leaks_into_a_send_now_is_seen(card, monkeypatch):
    monkeypatch.setattr(held, "said_when", lambda payload, now=None: WHEN[card])
    assert WHEN[card] in _ask({}), "the now-send test cannot see a time it never asked for"


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_send_for_later_is_asked_with_its_time_and_leaves_then(card):
    at = _tomorrow_at()
    q = _ask({"at": at})
    assert q == langs.spec(card).send_ready_confirm.format(who="Quinn Ferrer Soler (WhatsApp)", text="w_on my way",
                                                           when=WHEN[card]), q
    got = send._a_send_to("send_to", {"contact": "Quinn Ferrer Soler", "text": "w_on my way", "at": at})
    want = datetime.fromisoformat(at).timestamp()
    assert got["ok"] and got["result"]["scheduled_for"] == want, got
    queued = [o for o in (md.load_db().get("outbox") or []) if o.get("ref") == got["result"]["ref"]]
    assert queued and queued[0].get("not_before") == want, "the send must wait until his time, not leave now"


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_a_question_without_its_time_is_seen(card, monkeypatch):
    monkeypatch.setattr(held, "said_when", lambda payload, now=None: "")
    assert WHEN[card] not in _ask({"at": _tomorrow_at()}), "the later-send test cannot see a question that lost its time"


TWO = {"es": "Quinn y Rowan", "en": "Quinn and Rowan"}


@pytest.fixture
def two(card):
    from widgets.contactos import data as cd
    cd.apply_action("add_contact", {"name": "Rowan Pike", "phone": "600 000 004"})
    cd.apply_action("set_channel", {"contactId": "c2", "platform": "whatsapp", "handle": "+34600000004"})
    return card


def _to_two(lang: str) -> dict:
    return {"contact": TWO[lang], "text": "w_on my way", "at": _tomorrow_at()}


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
    from widgets.mensajeria.outbound import several
    monkeypatch.setattr(several, "others_named", lambda said, hits, d: [])
    got = send._a_send_to("send_to", _to_two(two))
    assert got["ok"] and got["result"]["to"] == "Quinn Ferrer Soler", "the two-people test cannot see Rowan dropped"


# ── sandbox pass 9: the time arrived as `when` ─────────────────────────────────────────────────────────────────────
def _leave(payload: dict):
    from types import SimpleNamespace
    rec = SimpleNamespace(task_id="t9", uid="u9", playbook_chosen="message", started=0, depth=0, trace_id="",
                          surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)
    return exit_gate.leave(rec, "widget_data", {"widget_id": "mensajeria", "action": "send_to", "payload": payload})


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_time_sent_as_when_is_asked_with_its_time_and_leaves_then(card):
    """The worker's own spelling of the time is folded before the question (the exit door reads the call as the act
    will), so «Sí» schedules it; with a field the act does not read («confirmed») nothing is asked, and the corrected
    call is the one that leaves — scheduled, never now."""
    at = _tomorrow_at().replace("T", " ")
    asked = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "channel": "whatsapp", "when": at})
    assert asked.question.endswith(f"{WHEN[card].split(' 10:12')[0]} 10:12?") and not asked.refused, asked
    refused = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "when": at, "confirmed": True})
    assert refused.refused and "confirmed" in refused.refused and not refused.question, refused
    sent = send._a_send_to("send_to", dict(asked.payload["payload"]))
    assert sent["ok"] and sent["result"]["scheduled_for"] == datetime.fromisoformat(at).timestamp(), sent


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_a_time_whose_synonym_is_not_folded_is_refused_never_sent_now(card, monkeypatch):
    from widgets import contract
    monkeypatch.delitem(contract._ALIASES, "at")
    got = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "when": _tomorrow_at()})
    assert got.refused and "when" in got.refused and not got.question, "without the fold the guard still names it"


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_an_exit_door_that_does_not_fold_asks_with_no_time(card, monkeypatch):
    from widgets import contract
    monkeypatch.setattr(contract, "fold_aliases", lambda wid, action, payload: payload)
    got = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "channel": "whatsapp", "when": _tomorrow_at()})
    assert got.question and WHEN[card] not in got.question, "the time test cannot see the question that lost it"


# ── sandbox pass 12: a time it cannot read, and the doors that are not the worker's ─────────────────────────────────
FREE = {"es": "mañana a las 10:12", "en": "tomorrow at 10:12"}


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_time_it_cannot_read_is_refused_before_he_is_asked(card):
    """«when: mañana a las 10:12» reached the question with no time, and after his yes the task hung: the time the send
    cannot read is refused at the exit door, naming the field, before anything is asked or sent."""
    got = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "when": FREE[card]})
    assert got.refused and "bad_time" in got.refused and "`at`" in got.refused and not got.question, got


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_a_time_read_as_now_is_asked_with_no_time(card, monkeypatch):
    monkeypatch.setattr(held, "when", lambda payload, now=None: (0.0, ""))       # the old reading: unreadable = now
    got = _leave({"contact": "Quinn Ferrer Soler", "text": "w_on my way", "when": FREE[card]})
    assert got.question and not got.refused, "the bad-time test cannot see a question asked with no time"


def _http(action: str, payload: dict) -> dict:
    import asyncio
    import json
    from widgets import server_api
    return json.loads(asyncio.run(server_api.widget_action("mensajeria", {"action": action, "payload": payload})).body)


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_the_widget_route_schedules_a_send_for_later(card):
    at = _tomorrow_at().replace("T", " ")
    got = _http("send_to", {"contact": "Quinn Ferrer Soler", "text": "w_on my way", "when": at})
    assert got["ok"] and got["result"]["scheduled_for"] == datetime.fromisoformat(at).timestamp(), got
    assert _http("send_to", {"contact": "Quinn Ferrer Soler", "text": "w_x", "when": FREE[card]})["error"] == "bad_time"


@pytest.fixture
def chat(monkeypatch):
    from widgets.mensajeria import card_send
    target = {"platform": "whatsapp", "chatId": "34600000003@s.whatsapp.net", "name": "Quinn Ferrer Soler"}
    monkeypatch.setattr(card_send, "check", lambda db, payload: (target, None))
    return {"ref": "c-1", "text": "w_on my way", "chat": {"platform": "whatsapp", "chatId": target["chatId"]}}


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_the_cards_own_send_keeps_the_time(card, chat):
    at = _tomorrow_at()
    got = _http("send_draft", {**chat, "at": at})
    want = datetime.fromisoformat(at).timestamp()
    assert got.get("ok") and got.get("scheduled_for") == want, got
    rows = [o for o in (md.load_db().get("pending_reply") or []) if o.get("ref") == "c-1"]   # the queued order
    assert rows and rows[0].get("not_before") == want, "the card's Send left now: its time was dropped"


@pytest.mark.parametrize("card", ["es"], indirect=True)
def test_disarm_a_card_send_that_drops_the_time_leaves_now(card, chat, monkeypatch):
    from widgets.mensajeria import card_send
    real = card_send.send
    monkeypatch.setattr(card_send, "send", lambda payload, not_before=0.0: real(payload))
    _http("send_draft", {**chat, "at": _tomorrow_at()})
    rows = [o for o in (md.load_db().get("pending_reply") or []) if o.get("ref") == "c-1"]
    assert rows and not rows[0].get("not_before"), "the card-send test cannot see a time dropped"
