"""A message asked for later is asked WITH its time, and leaves then (V2-950 S0).

His engine, a scheduled WhatsApp: `send_to` declared no time, so «mándale mañana a las 10:12…» could only be asked as
«¿Se lo mando?» — a yes to that reads as «now». Now `send_to` declares `at` / `in_minutes` as `send_draft` does
(`held.when`, the one reader), the card hands its question the WHEN (`confirm_values`, the same hook that names who
and by which channel) and the language pack's line carries the slot: «¿Se lo mando mañana a las 10:12?».

Three sends, ES and EN, each with its disarm: one now (no time in the question), one for later (the time in the
question and on the queued send), and one to several people (the time survives when the card cannot name one person).
"""
from __future__ import annotations

import time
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


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_a_send_to_several_people_names_them_all_with_its_time(card):
    q = exit_gate.ready_question("mensajeria", "send_to", {"to": ["Rowan Pike", "Lena Ortiz"],
                                                           "text": "w_on my way", "in_minutes": 24 * 60})
    assert "Rowan Pike" in q and "Lena Ortiz" in q, q
    hm = time.strftime("%H:%M", time.localtime(time.time() + 24 * 3600))
    assert q.rstrip("?").endswith(f"{WHEN[card].split(' 10:12')[0]} {hm}"), q


@pytest.mark.parametrize("card", LANGS, indirect=True)
def test_disarm_several_people_lose_the_time_when_the_card_names_nobody(card, monkeypatch):
    real = md.confirm_values                    # the old shape: no single person resolved → no values at all
    monkeypatch.setattr(md, "confirm_values",
                        lambda action, payload: real(action, payload) if send._sent_to(dict(payload)).get("ok") else {})
    assert md.confirm_values("send_to", {"to": ["Rowan Pike"], "in_minutes": 60}) == {}, "the disarm did not land"
    q = exit_gate.ready_question("mensajeria", "send_to", {"to": ["Rowan Pike", "Lena Ortiz"],
                                                           "text": "w_on my way", "in_minutes": 24 * 60})
    assert WHEN[card].split(" 10:12")[0] not in q, "the several-people test cannot see a time lost with the card's names"
