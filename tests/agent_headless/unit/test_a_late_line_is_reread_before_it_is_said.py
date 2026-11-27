"""A line said out of turn is re-read before it reaches him (node 2.1884, V2-950 A5).

The out-of-turn mouth (`notices.notify`) said what a door handed it — «I couldn't set that», «it's done» — even when
the fact had moved by the time it spoke: the line is worded by a model first, it may wait for the manager's free
moment, and meanwhile he stopped the song, a retry made it good, or the screen finally showed it. Now a line that
asserts an act's end state carries it (`detail.asserts`, built by `spec.asserting` or the circuit's own entry), and
ONE check re-reads it right before it reaches him (`notice_ask.moot` → `circuit.still_owed`): when `notify` takes it,
when the manager takes a claimed line (`NoticesOwed.next`), and when an owed one is retried or drained to a screen.

  · a «not done» line: not said when the end state now reads met, when a later write of the same action made it good,
    when a later order of his changed it (`relieved`), or when the app's own tell already said it — unless the line IS
    that tell (`tell`);
  · a «done» line: not said when the end state now reads unmet;
  · unreadable, or no end state kept: said, as before — never dropped on a guess.

The circuit's own correction reads the same function (`_settle_unmet_inline` → `still_owed`).

Disarm: `notify` without the re-read → the stale line is said (red).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from memory import db as memdb
from nucleo.circuit import served_writes, spec, verify
from nucleo.pulse import notices


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db(); memdb.get_db(); spec.reset(); served_writes.reset()
    yield
    spec.reset(); served_writes.reset(); memdb.reset_db()


@pytest.fixture
def heard(monkeypatch):
    """The voice door, recorded; a screen in front of him."""
    from voice import proactive
    said = []

    async def fake(title, text, **kw):
        said.append(text)
        return True
    monkeypatch.setattr(proactive, "notify", fake)
    monkeypatch.setattr(notices, "someone_looking", lambda: True)
    monkeypatch.setattr(notices, "push", lambda row: 0)
    return said


@pytest.fixture
def now_reads(monkeypatch):
    """What the act's end state reads as NOW (a field the clause compares): settable per test."""
    v = {"v": "Ixora"}
    monkeypatch.setattr(verify, "current_value", lambda clause: v["v"])
    return v


def _act(widget="probe", action="set", row="row-1") -> dict:
    e = spec.open({"widget": widget, "field": "here.title", "is": "Ixora"}, text="w1", widget=widget, action=action,
                  trace="T1", now=time.time() - 1)
    e["row"] = row
    return e


def _say(line: str, verdict: str, row="row-1", **kw) -> dict:
    return asyncio.run(notices.notify("probe", line, task_id=row, kind="info",
                                      detail={"asserts": spec.asserting(row, verdict, **kw)}))


def test_a_not_done_line_still_true_is_said(heard, now_reads):
    _act()
    now_reads["v"] = "Quillon"
    assert _say("I couldn't set it", "unmet")["state"] == "spoken" and heard == ["I couldn't set it"]


def test_a_not_done_line_whose_act_came_true_since_is_never_said(heard, now_reads):
    _act()
    got = _say("I couldn't set it", "unmet")
    assert got["state"] == "dropped" and heard == [], got
    assert notices.get(got["id"])["state"] == "dropped"


def test_a_done_line_whose_act_reads_unmet_now_is_never_said(heard, now_reads):
    _act()
    now_reads["v"] = "Quillon"
    assert _say("It's set", "met")["state"] == "dropped" and heard == []


def test_a_done_line_still_true_is_said(heard, now_reads):
    _act()
    assert _say("It's set", "met")["state"] == "spoken" and heard == ["It's set"]


def test_a_later_order_of_his_in_another_turn_relieves_the_line(heard, now_reads, monkeypatch):
    _act(widget="musica", action="play")
    now_reads["v"] = "Quillon"
    monkeypatch.setattr(spec, "_turn", lambda: "T2")
    served_writes.note("musica", "pause", "", {"ok": True}, now=time.time())
    assert _say("The song didn't start", "unmet")["state"] == "dropped" and heard == []


def test_a_retry_that_made_it_good_takes_the_correction(heard, now_reads):
    _act()
    now_reads["v"] = "Quillon"
    served_writes.note("probe", "set", "", {"ok": True}, now=time.time())
    assert _say("I couldn't set it", "unmet")["state"] == "dropped" and heard == []


def test_the_apps_own_tell_is_not_silenced_by_itself(heard, now_reads, monkeypatch):
    from widgets import late_report
    _act()
    now_reads["v"] = "Quillon"
    monkeypatch.setattr(late_report, "falsified_since", lambda wid, born: True)
    assert _say("The app says it didn't play", "unmet", tell=True)["state"] == "spoken"
    heard.clear()
    got = asyncio.run(notices.notify("probe", "Circuit: not done", key="circuit:x", kind="info",
                                     detail={"asserts": spec.asserting("row-1", "unmet")}))
    assert got["state"] == "dropped" and heard == [], "the app already told him: the circuit's line is not said twice"


def test_unreadable_or_no_end_state_is_said_as_before(heard, now_reads):
    _act()
    now_reads["v"] = None
    assert _say("I couldn't set it", "unmet")["state"] == "spoken"
    assert spec.asserting("row-unknown", "unmet") is None
    got = asyncio.run(notices.notify("probe", "Nothing kept", task_id="row-unknown", kind="info",
                                     detail={"asserts": spec.asserting("row-unknown", "unmet")}))
    assert got["state"] == "spoken"


def test_a_line_claimed_for_the_manager_is_reread_when_he_takes_it(now_reads, monkeypatch):
    from nucleo.conversation_host import owed
    from nucleo.pulse import notice_claim
    _act()
    now_reads["v"] = "Quillon"
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    got = _say("I couldn't set it", "unmet")
    assert got["state"] == "claimed", got
    now_reads["v"] = "Ixora"                                  # it came true while the line waited for its moment
    assert owed.NoticesOwed().next("w") is None
    assert notices.get(got["id"])["state"] == "dropped"


def test_the_circuits_own_correction_reads_the_same_function(now_reads, monkeypatch):
    from nucleo import circuit
    told = []
    monkeypatch.setattr(circuit, "_say_now", lambda e, missing, **k: told.append(e["id"]) or True)
    e = _act()
    now_reads["v"] = "Quillon"
    served_writes.note("probe", "set", "", {"ok": True}, now=time.time())
    circuit._settle_unmet_inline(e, time.time())
    assert told == [], "made good since: the correction is not said"
    e2 = _act(row="row-2")
    circuit._settle_unmet_inline(e2, time.time() + 5)
    assert told == [], "made good by the same action's write: its later act too"
    served_writes.reset()
    e3 = _act(row="row-3")
    circuit._settle_unmet_inline(e3, time.time())
    assert told == [e3["id"]]


def test_what_a_line_asserts_names_its_row_where_the_end_state_is_saved(now_reads):
    """The claim names the ROW as well as the entry: the row keeps the act's end state (`spec.persist`, a one-step
    row included), so a re-read past the ledger's sweep or a restart has somewhere to read it from."""
    e = _act(row="row-9")
    assert spec.asserting("row-9", "unmet") == {"spec": e["id"], "row": "row-9", "is": "unmet"}
