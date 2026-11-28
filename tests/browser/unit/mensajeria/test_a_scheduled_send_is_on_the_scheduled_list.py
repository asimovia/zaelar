"""A message for later is on his «Scheduled» list, with who, the platform, the time and a cancel (V2-953, node 4.706).

A send asked for later lived only in the messaging queue: the «Scheduled» sub-tab read the `tasks` table, so a
message due at 16:00 was nowhere he looks for his scheduled work. The list now READS the queue (`held.board_rows`,
joined in `ledger.board("scheduled")`), never a copy, and its delete is the card's own `cancel_send` by `ref`.
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from nucleo.circuit import ledger

ENGINE = Path(__file__).resolve().parents[4]


@pytest.fixture
def card(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    monkeypatch.setattr(ledger._ts, "tasks_where", lambda **k: [])
    from widgets.mensajeria import data as md
    db = md.load_db()
    at = time.time() + 3 * 3600
    db.setdefault("pending_send", []).append({"ref": "r-1", "platform": "whatsapp", "to": "+34600000003",
                                              "chatId": "", "name": "Quinn Ferrer Soler", "contactId": "c1",
                                              "text": "w_on my way", "not_before": at, "scheduled": True})
    store.save(md.WIDGET_ID, db)
    return md, at


def test_the_scheduled_list_shows_the_send_with_who_how_and_when(card):
    _, at = card
    rows = ledger.board("scheduled")
    assert [(r["id"], r["title"], r["goal"], r["schedule"]["next_run"]) for r in rows] == \
        [("send:r-1", "Quinn Ferrer Soler · WhatsApp", "w_on my way", pytest.approx(at))]
    assert rows[0]["contactId"] == "c1" and rows[0]["mode"] == "scheduled"


def test_its_cancel_takes_it_out_of_the_queue_and_off_the_list(card):
    md, _ = card
    assert md.apply_action("cancel_send", {"ref": "r-1"}).get("ok") is True
    assert ledger.board("scheduled") == [] and not md.load_db().get("pending_send")


def test_its_outbox_row_ends_cancelled_so_nobody_waits_on_it(card):
    md, _ = card
    from widgets.mensajeria import sent
    db = md.load_db()
    sent.outbox_open(db, "r-1", {"platform": "whatsapp", "to": "+34600000003", "name": "Quinn Ferrer Soler"}, "w_on my way")
    from widgets import store
    store.save(md.WIDGET_ID, db)
    md.apply_action("cancel_send", {"ref": "r-1"})
    row = next(r for r in md.load_db().get("outbox") or [] if r.get("ref") == "r-1")
    assert (row["state"], row["reason"]) == ("failed", "cancelled")


def test_the_lists_delete_of_a_send_takes_the_cards_cancel_not_the_cron():
    src = (ENGINE / "frontend/app/services/procesos-bridge.js").read_text()
    assert 'startsWith("send:")' in src and '"cancel_send"' in src


def test_disarm_without_the_join_the_send_is_nowhere_on_the_list(card, monkeypatch):
    from widgets.mensajeria import held
    monkeypatch.setattr(held, "board_rows", lambda db, now=None: [])
    assert ledger.board("scheduled") == [], "the test cannot see the join it claims to read"
