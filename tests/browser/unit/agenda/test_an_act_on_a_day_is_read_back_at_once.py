"""An act on a day field is read back at once, and a refused one owes nothing (INI-083, after #571).

Measured on the Tester's lab: every accepted `add_meeting` took ~5 s from claim to receipt (10–17 ms before #571),
and the model was told the act failed when it was done. Two classes, both fixed in their owner:
- the end state of a call the door REFUSED stayed open (it was opened before the op), so a later receipt waited out
  its deadline: a refused act's spec is withdrawn at the refusal (`data_ops.dispatch_and_report`), for every act;
- the end state was rendered from the coded payload (`<code> YYYY-MM-DD`) and compared with the bare date the row
  keeps, so it never matched: the spec reads the call through the door's own reader (`card_call` →
  `field_types.coerce`), the one the act runs through.
Real act through the real door (`widgets.dispatch_tag` → `server_api._dispatch` → the agenda), real spec, real
`circuit.confirm`. Varied: a meeting with an hour, a task, a reminder; refused by the calendar check (`day_mismatch`).
Disarms: `card_call` without `coerce` → the read-back is not `met` at once → red; no withdraw at the refusal → an
open spec stays → red; the spec born before the dry door → a refused call is born one → red; its copy on the row kept
→ red.
Limit: «refused» is `op_receipt.failed` — an owner that broke HALFWAY reads the same, and nothing here checks what it
may have left changed in the product.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time

import pytest

from nucleo import circuit
from nucleo.acts import data_ops
from nucleo.circuit import spec
from widgets import field_types

DAY = dt.date.today() + dt.timedelta(days=9)
CODED = f"{field_types.WEEKDAYS[DAY.weekday()]} {DAY.isoformat()}"
WRONG = f"{field_types.WEEKDAYS[(DAY.weekday() + 1) % 7]} {DAY.isoformat()}"


@pytest.fixture
def door(tmp_path, monkeypatch):
    from nucleo.circuit import compose
    from nucleo.request import inline_ask, model
    from widgets import store
    from widgets.agenda import gcal
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(gcal, "svc", lambda: None)                       # never a real Google Calendar
    monkeypatch.setattr(inline_ask, "claim", lambda *a, **k: ("", False))
    monkeypatch.setattr(model, "opened", lambda *a, **k: "")             # no request row in anybody's database
    monkeypatch.setattr(compose, "superseded", lambda *a, **k: None)

    async def _quiet(*a, **k):
        return False
    monkeypatch.setattr(data_ops, "report_failure", _quiet)
    spec.reset()
    yield
    spec.reset()


def _act(action, payload):
    box: dict = {}
    t0 = time.monotonic()
    res = asyncio.run(data_ops.dispatch_and_report("agenda", action, payload, spec_box=box))
    return res, box.get("entry"), t0


@pytest.mark.parametrize("action, payload", [
    ("add_meeting", {"title": "w_Dentista", "date": f"{CODED} 10:00", "startTime": "10:00"}),
    ("add_meeting", {"title": "w_Cena", "date": CODED, "startTime": "21:30"}),
    ("add_task", {"title": "w_Caldera", "date": CODED}),
])
def test_an_accepted_coded_day_is_read_back_met_within_ms(door, action, payload):
    res, entry, t0 = _act(action, payload)
    assert res.get("ok") is not False, res
    assert entry is not None, f"agenda:{action} declares the end state this test reads"
    assert circuit.confirm(entry, wait_s=3.0) == "met"
    assert time.monotonic() - t0 < 1.0, "the receipt never waits out the clock over an act that landed"


@pytest.mark.parametrize("date", [WRONG, DAY.isoformat()], ids=["day_mismatch", "day_form"])
def test_a_refused_day_is_never_born_an_end_state(door, monkeypatch, date):
    from voice import observer
    seen: list = []
    monkeypatch.setattr(observer, "emit", lambda kind, label="", **k: seen.append((kind, label)))
    res, entry, _ = _act("add_meeting", {"title": "w_Correr", "date": date, "startTime": "09:00"})
    assert res.get("error") in ("day_mismatch", "day_form"), res
    assert entry is None and not spec.open_specs(), "a call the door refused owes nothing: no later receipt waits on it"
    assert not [x for x in seen if x[0] == "spec"], f"no end state is born for it, so none looks open forever: {seen}"


def test_an_end_state_withdrawn_after_its_birth_is_closed_on_the_timeline(door, monkeypatch):
    from voice import observer
    seen: list = []
    monkeypatch.setattr(observer, "emit", lambda kind, label="", **k: seen.append((kind, label)))
    e = spec.open({"widget": "agenda", "collection": "meetings"})
    spec.withdraw(e)
    spec.withdraw(e)
    assert [lb for k, lb in seen if k == "spec"] == ["🎯 spec: nace con la petición", "↩️ spec: retirada — el acto no corrió"]


def test_after_a_refusal_the_corrected_call_is_read_back_at_once(door):
    _act("add_meeting", {"title": "w_Correr", "date": WRONG, "startTime": "09:00"})
    res, entry, t0 = _act("add_meeting", {"title": "w_Correr", "date": CODED, "startTime": "09:00"})
    assert res.get("ok") is not False, res
    assert circuit.confirm(entry, wait_s=3.0) == "met" and time.monotonic() - t0 < 1.0
    assert [e for e in spec.open_specs() if e is not entry] == []


def test_a_withdrawn_end_state_leaves_no_copy_a_restart_would_judge(door, monkeypatch):
    """Its copy on the row (`persist`, read by `ledger.settle_unclaimed` after a restart) goes with it — only the copy
    it wrote: a newer end state of the same row stays."""
    from nucleo.circuit import ledger
    kept: dict = {}
    store = type("S", (), {"artifact_put": lambda self, uid, slot, v: kept.__setitem__((uid, slot), v),
                           "artifact_get": lambda self, uid, slot: kept.get((uid, slot))})()
    monkeypatch.setattr(ledger, "store", lambda: store)
    old = spec.open({"widget": "agenda", "collection": "meetings"}, now=1.0)
    spec.persist("r1", old)
    spec.withdraw(old, row="r1")
    assert not spec.of_task("r1"), "a restart finds nothing owed by an act that did not run"
    new = spec.open({"widget": "agenda", "collection": "meetings"}, now=2.0)
    spec.persist("r1", new)
    spec.withdraw(old, row="r1")
    assert spec.of_task("r1")["born"] == 2.0, "a newer end state of the row is never taken with it"
