"""An act's receipt waits for its effect to be read back where it lives (`circuit.confirm`, F-A of «nothing done
without checking it»).

«Open the group»: the receipt said `opened` the moment the order was queued, the model said «it's open», and the screen
never confirmed it. Now the door reads the act's end state, sleeps on the screens' one alarm (`screen_orders.wait`, rung
by an order's answer and by every state report) and returns the verdict: `met` as soon as the surface reports it,
`started` when the clock (`state_render.PENDING_S`) runs out with nothing seen, `unverifiable` when there is nothing to
read. The switch `circuit.receipt_waits` (genesis, per install in circuit.json) is the rollback. Invented people.

Disarm: `screen_orders.wait` that never sleeps → the report that lands while the door waits is missed → red.
"""
from __future__ import annotations

import json
import threading
import time

import pytest

from nucleo import circuit
from nucleo.circuit import spec
from voice import screens
from widgets import screen_orders, state, store

A = "desktop:aaa"
NAME = "Odile Varga"
OPEN = f"{NAME} (whatsapp)"


@pytest.fixture
def world(monkeypatch, tmp_path):
    from server import canvas_api
    from widgets.mensajeria import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    screen_orders._reset_for_tests()
    spec.reset()
    db = data.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}}
    store.save("mensajeria", db)
    screens.attach(A)
    monkeypatch.setattr(canvas_api, "_BY_DEV", {A: {"open": ["mensajeria"]}})
    yield
    spec.reset()
    state._reset_for_tests()
    screens._reset_for_tests()
    screen_orders._reset_for_tests()


def _say(n, thread_open):
    code, got = state.report("mensajeria", {"dev": A, "mount": "m1", "n": n, "full": True,
                                            "patch": {"thread_open": thread_open}, "ack": state.stamp("mensajeria")})
    assert code == 200, got


def _act():
    e = spec.open_for_action("mensajeria", "open", {"name": NAME})
    assert e is not None, "mensajeria:open declares the end state this test reads"
    e["born"] = time.time() + 0.001
    return e


def test_a_report_that_lands_while_the_door_waits_is_met_at_once(world):
    _say(1, "")
    e = _act()
    threading.Timer(0.3, _say, args=(2, OPEN)).start()
    t0 = time.time()
    assert circuit.confirm(e, wait_s=3.0) == "met"
    assert time.time() - t0 < 2.0, "the door woke on the report, it did not sleep out its clock"
    assert e["status"] == "met", "settled met here: the pulse never says it again"


def test_nothing_seen_when_the_clock_runs_out_is_started_never_done(world):
    _say(1, "")
    e = _act()
    assert circuit.confirm(e, wait_s=0.3) == "started"
    assert e["status"] == "started", "not settled: past the grace, unmet is the pulse's to decide"


def test_nothing_to_read_is_unverifiable(world):
    assert circuit.confirm(None) == "unverifiable"


def test_any_report_rings_the_alarm(world):
    mark = screen_orders.heard()
    _say(1, "")
    assert screen_orders.wait(mark, 0.0), "a state report is a screen speaking"


def test_the_switch_is_on_by_default_and_a_per_install_false_rolls_it_back(world, monkeypatch, tmp_path):
    from nucleo import workspace
    assert circuit.receipt_waits() is True
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "circuit.json").write_text(json.dumps({"receipt_waits": False}), encoding="utf-8")
    monkeypatch.setattr(workspace, "root", lambda: tmp_path)
    assert circuit.receipt_waits() is False


def test_disarmed_a_door_that_does_not_wait_misses_the_report(world, monkeypatch):
    monkeypatch.setattr(screen_orders, "wait", lambda since, timeout: False)
    _say(1, "")
    e = _act()
    threading.Timer(0.3, _say, args=(2, OPEN)).start()
    assert circuit.confirm(e, wait_s=3.0) == "started", "without the wait the receipt is the call's, not the effect's"
    time.sleep(0.4)


def test_a_contrary_report_inside_the_wait_is_started_never_unmet(world):
    """C2: a surface still loading reports the other chat; unmet is the pulse's, past its grace — never the receipt's."""
    _say(1, "")
    e = _act()
    threading.Timer(0.1, _say, args=(2, "Ines Okafor (telegram)")).start()
    assert circuit.confirm(e, wait_s=0.5) == "started"
    assert e["status"] == "started", "not settled: the pulse decides"


@pytest.mark.parametrize("ending", ["unverifiable", "unmet", "met"])
def test_an_ending_the_door_already_wrote_is_the_receipt_at_once(world, ending):
    """One receipt, one verdict: what the data-op door settled (a pause on what was already paused: unverifiable)."""
    _say(1, "")
    e = _act()
    circuit.settle(e, verdict=ending)
    t0 = time.time()
    assert circuit.confirm(e, wait_s=3.0) == ending
    assert time.time() - t0 < 0.5, "no wait over an ending already written"


def test_an_act_that_declares_its_end_unreadable_ends_unverifiable_never_it_is_done(monkeypatch):
    """`done_when_unreadable` with no `done_when` is not «It is done.» (`undeclared`): the row agrees with its receipt."""
    from nucleo.acts import data_ops
    from widgets import effects
    man = {"actions": {"w_nudge": {"done_when_unreadable": "the far app keeps no trace of a nudge"}}}
    monkeypatch.setattr(effects, "_manifest", lambda wid: man)
    said = []
    monkeypatch.setattr(circuit, "settle", lambda *a, **k: said.append(k))
    data_ops._write_ending("r1", "w_card", "w_nudge", {"ok": True}, None, None, False)
    assert said and said[0]["verdict"] == "unverifiable" and said[0]["outcome"] == "the far app keeps no trace of a nudge"


def test_an_ending_outside_the_four_is_said_in_them(world):
    _say(1, "")
    e = _act()
    circuit.settle(e, verdict="cannot")
    assert circuit.confirm(e, wait_s=3.0) == "unmet"


def test_a_read_whose_answer_is_the_product_ends_met(monkeypatch):
    from nucleo.acts import data_ops
    from nucleo.circuit import spec as _spec
    monkeypatch.setattr(_spec, "template_of", lambda wid, action: {"door": "answer", "reads": "its answer"})
    said = []
    monkeypatch.setattr(circuit, "settle", lambda *a, **k: said.append(k))
    data_ops._write_ending("r1", "w_card", "w_look", {"ok": True}, None, None, False)
    assert said and said[0]["verdict"] == "met"


def test_an_act_with_no_end_state_read_is_never_it_is_done(monkeypatch):
    """D3: with no end state to read (none declared, or one its payload cannot render) an act ends `unverifiable` with
    its reason — never `undeclared`, «It is done.», which is a worker's task whose product is words."""
    from nucleo.acts import data_ops
    from nucleo.circuit import spec as _spec
    from widgets import effects
    monkeypatch.setattr(_spec, "template_of", lambda wid, action: None)
    monkeypatch.setattr(effects, "_manifest", lambda wid: {"actions": {"w_tap": {}}})
    said = []
    monkeypatch.setattr(circuit, "settle", lambda *a, **k: said.append(k))
    data_ops._write_ending("r1", "w_card", "w_tap", {"ok": True}, None, None, False)
    assert said and said[0]["verdict"] == "unverifiable" and said[0]["outcome"], said
