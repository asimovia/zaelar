"""A later order of his on the same card relieves an earlier one still owed: neither retried nor corrected (C03).

Circuit C03 (2026-11-25, 4 of 4 on a copy of his state): «ponme una canción» left `play`'s end state owed, «para la
música» said «Parado.», and 15 s later the pulse ran `play`'s declared next step (`on_unmet`) and the song came back.
Now an order of his in a LATER turn that starts or stops the card's output (its producer's `produce`/`suspend`, the
stop's suspension included) settles the earlier order in silence, unmet or unreadable; a volume change, another op of
the same request, or the circuit's own step relieves nothing.

Disarm: make `circuit._relieved` return False and the first test goes red.
"""
from __future__ import annotations

import pytest

from memory import db as memdb
from nucleo import circuit
from nucleo.circuit import served_writes, spec

PLAYING = {"widget": "musica", "field": "here.title", "expect": "changed"}


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db(); memdb.get_db(); spec.reset(); served_writes.reset()
    yield
    spec.reset(); served_writes.reset(); memdb.reset_db()


def _tick(monkeypatch, *, turn: str = "", step: bool = False, act: str = "pause", read=False) -> dict:
    seen = {"retried": 0, "said": 0}
    monkeypatch.setattr(circuit, "_next_step", lambda e, now: bool(seen.__setitem__("retried", 1)) or True)
    monkeypatch.setattr(circuit, "_say_now", lambda *a, **k: bool(seen.__setitem__("said", 1)) or True)
    monkeypatch.setattr(spec, "attest", lambda e, now=None: read)
    e = spec.open(PLAYING, text="ponme una canción", widget="musica", action="play", trace="T1", now=1000.0)
    if turn:
        monkeypatch.setattr(spec, "_turn", lambda: turn)
        mark = served_writes.STEP.set(step)
        served_writes.note("musica", act, "", {"ok": True}, now=1010.0)
        served_writes.STEP.reset(mark)
    circuit.tick(now=1000.0 + circuit.INLINE_GRACE_S)
    return {**seen, "owed": e in spec.open_specs(now=1000.0 + circuit.INLINE_GRACE_S)}


def test_his_later_order_on_the_card_relieves_the_earlier_one(monkeypatch):
    assert _tick(monkeypatch, turn="T2") == {"retried": 0, "said": 0, "owed": False}


def test_an_unreadable_order_he_stopped_is_relieved_too(monkeypatch):
    assert _tick(monkeypatch, turn="T2", read=None)["owed"] is False


def test_a_volume_change_relieves_nothing(monkeypatch):
    assert _tick(monkeypatch, turn="T2", act="set_volume")["retried"] == 1


def test_an_op_of_the_same_request_relieves_nothing(monkeypatch):
    assert _tick(monkeypatch, turn="T1")["retried"] == 1


def test_the_circuits_own_step_relieves_nothing(monkeypatch):
    assert _tick(monkeypatch, turn="T2", step=True)["retried"] == 1


def test_with_no_later_order_the_declared_next_step_runs(monkeypatch):
    assert _tick(monkeypatch)["retried"] == 1
