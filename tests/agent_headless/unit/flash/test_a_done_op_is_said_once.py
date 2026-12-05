"""A mutation the request record already shows is not listed twice (V2-778 F2-19, 2026-10-02).

Two blocks of the live state told the model what had just happened: the request rows («what he asked for lately,
and how each ended», `task_block.recent_lines`) and the done-ops ring (`live_blocks.done_ops_lines`). Every voice or
chat order that changed a card was in BOTH. They are not the same source, though: the ring is written at the widget
funnel and also carries what the operator did with a CLICK, which opens no row — the V2-707 incident («I haven't
deleted anything» over two sweeps) is exactly an act the rows would not show. So the ring keeps listing what no row
shows, and always keeps its two instructions (a destructive act happened; a card that is not on screen).
"""
from __future__ import annotations

import time

import pytest

from nucleo import done_ops as D
from nucleo import done_lines as live_record


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    D.reset()
    monkeypatch.setattr(live_record, "_is_open", lambda wid: True)
    yield
    D.reset()


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    from memory import db as memdb
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


@pytest.fixture(autouse=True)
def _no_turn_left_behind():
    from nucleo.request import model as request_row
    token = request_row._TURN.set(None)
    yield
    request_row._TURN.reset(token)


def _settled_order(words: str, widget: str, action: str) -> str:
    """His order through the product's own doors: its request row opens on the act and settles met, with no
    outcome of its own (the act lives beside the row, never in its result)."""
    from nucleo import circuit
    from nucleo.request import model as request_row
    request_row.begin(words)
    uid = request_row.opened(widget, action)
    circuit.settle(row=uid, verdict="met")
    return uid


def _rows(monkeypatch, rows):
    from nucleo.circuit import ledger as T
    store = T.store()
    monkeypatch.setattr(store, "tasks_where", lambda **k: rows, raising=False)


@pytest.mark.parametrize("words,widget,action", [("move the dentist to friday", "agenda", "move_meeting"),
                                                 ("pon la leche en la lista", "lista", "add_item")])
def test_an_order_the_rows_show_is_not_listed_again(fresh_db, words, widget, action):
    from nucleo.circuit import ledger as T
    uid = _settled_order(words, widget, action)
    assert T.store().task_get(uid)["outcome"] == "", "the act is not the row's result"
    D.note(widget, action, {"title": "x"})
    assert live_record.done_ops_lines() == [], "the act is already on the request record: once is enough"


def test_a_click_no_row_shows_is_still_said(monkeypatch):
    _rows(monkeypatch, [])
    D.note("agenda", "clear_range", {"date": "2026-10-17"}, n=5, destructive=True)
    lines = live_record.done_ops_lines()
    assert lines and "agenda:clear_range" in lines[0] and "TIENE RAZÓN" in lines[0]


def test_a_destructive_order_keeps_its_instruction_even_when_the_rows_show_it(fresh_db):
    _settled_order("borra el viernes", "agenda", "clear_range")
    D.note("agenda", "clear_range", {}, n=4, destructive=True)
    lines = live_record.done_ops_lines()
    assert lines and "TIENE RAZÓN" in lines[0], "the rule V2-707 paid for never leaves"
