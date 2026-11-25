"""V2-807 T-10 — a held draft is part of the agent's state while it exists, whichever cards are open.

The class (live, 2026-10-26): the draft's body and its `open_draft` verb reached the prompt only through the mail
card's digest, i.e. only while that card was on screen. With every card closed the model had a title, «draft
waiting for his OK» and `send_draft` — no body, no way to show it — and said it did not have the draft.

Now the row itself carries its recipient, subject, a bounded excerpt and the declared actions that act on it, through
the ONE source every turn reads (`nucleo/pending_work.py`), and the card's digest no longer repeats it. Email and
WhatsApp, Spanish and English text.
"""
from __future__ import annotations

import pytest

from widgets import store as wstore
from widgets.mensajeria import data, inbox_read


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    from widgets.contactos import data as cd
    cd.apply_action("add_contact", {"name": "Rowan Pike", "phone": "+34600111222"})
    cd.apply_action("set_channel", {"contactId": "c1", "platform": "whatsapp", "handle": "+34600111222"})
    from nucleo import pending_work
    pending_work.forget_cache()
    yield
    pending_work.forget_cache()


def _lines() -> str:
    from nucleo import pending_work
    from nucleo.conversation_host import memory_read
    pending_work.forget_cache()
    return "\n".join(l for l in memory_read._open().splitlines() if " · held · " in l)   # the rows a widget holds


def test_with_every_card_closed_open_carries_the_draft_to_whom_and_what():
    data.apply_action("draft", {"contact": "partners@booking.example", "subject": "API access",
                                "text": "Hola, queremos acceso a vuestra API de reservas. Un saludo, Zaelar"})
    block = _lines()
    assert "partners@booking.example" in block and "API access" in block, "«do you have it?» names who and what"
    assert block and "send_draft" not in block, "information: it names no act of the manager's"


def test_a_whatsapp_draft_in_english_is_state_too_and_its_line_is_bounded():
    data.apply_action("draft", {"contact": "Rowan Pike", "text": "See you at four — " + "long words " * 80})
    line = next(l for l in _lines().splitlines() if "Rowan Pike" in l)
    assert "See you at four" in line and len(line) < 160


def test_the_card_digest_no_longer_repeats_the_held_draft():
    data.apply_action("draft", {"contact": "partners@booking.example", "text": "Hola, queremos acceso a la API."})
    assert "BORRADOR esperando su OK" not in inbox_read.prompt_digest(), "one source: the pending-work row"
    assert "queremos acceso" in _lines()


def test_nothing_held_adds_nothing():
    assert _lines() == ""
