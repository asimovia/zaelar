"""INI-083 N5: the acceptance check had ONE 60 s for every criterion of a draft, while criteria call live sources; a
green draft was refused because one source was slow («its python did not finish in 60 s»), and nothing said which.

Now each criterion has its own time (`budgets.CRITERION_SECONDS`): past it, THAT criterion is unchecked and named, and
the others are still measured. And all of them together have a ceiling (`budgets.ACCEPT_SECONDS`): what was measured
before it stands, the criteria not reached are unchecked and say the total ran out.

Varied: the slow criterion first, in the middle, last; the total ceiling reached by a real child process. Disarms: no
per-criterion bound → the slow one takes the others (red); no partial answer → the measured ones are lost (red).
"""
from __future__ import annotations

import json
import os
import time

import pytest

from widgets import acceptance
from widgets.check import accept, budgets, child, data

WID = "zztime"


@pytest.fixture(autouse=True)
def _the_network_comes_back(monkeypatch):
    """`child.criteria` is the CHILD's body: its offline pass closes the network for the whole process
    (`host_child.close_network`, a patch of `socket`). Run here, inside the test process, that patch would outlive
    the test and every later test that opens a local server would wait for a connection that can never be made.
    The patched attributes are put back when each test ends."""
    import socket
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, getattr(socket, name))
    monkeypatch.setattr(socket.socket, "connect", socket.socket.connect)


@pytest.mark.parametrize("slow", [0, 1, 2])
def test_a_slow_criterion_is_unchecked_and_named_and_the_others_are_measured(tmp_path, monkeypatch, slow):
    crits = [{"criterion": f"c{n}", "check": {"action": f"a{n}"}} for n in range(3)]
    monkeypatch.setattr(budgets, "CRITERION_SECONDS", 1)
    monkeypatch.setattr("widgets.paths.dir_for", lambda wid: str(tmp_path))
    open(tmp_path / "data.py", "w").close()
    monkeypatch.setattr(acceptance, "read", lambda folder: crits)

    def one(mod, wid, check):
        if check["action"] == f"a{slow}":
            time.sleep(5)
        return {"status": "met", "evidence": "ok"}
    monkeypatch.setattr(child, "_criterion", one)
    result = str(tmp_path / "result.json")
    t0 = time.monotonic()
    got = child.criteria(WID, result)["criteria"]
    assert time.monotonic() - t0 < 4
    assert got[str(slow)]["status"] == "unchecked" and "1 s" in got[str(slow)]["evidence"], got
    assert all(got[str(n)]["status"] == "met" for n in range(3) if n != slow), got
    assert json.load(open(result))["criteria"] == got, "the answer so far is on disk after each criterion"


_DATA = '''
import time


def view_data(q=""):
    return {"n": 1}


def apply_action(action, payload):
    if action == "slow":
        time.sleep(30)
    return {"ok": True}
'''


def test_past_the_total_what_was_measured_stands_and_the_rest_is_named(tmp_path, monkeypatch):
    folder = tmp_path / WID
    folder.mkdir()
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps({"id": WID, "title": "Time zz", "screens": "shared", "uses": [],
                                                      "actions": {"fast": {"desc": "fast"}, "slow": {"desc": "slow"}}}))
    (folder / "acceptance.json").write_text(json.dumps({"criteria": [
        {"id": "c0", "slice": 1, "criterion": "fast answers", "check": {"action": "fast"}},
        {"id": "c1", "slice": 1, "criterion": "slow answers", "check": {"action": "slow"}}]}))
    monkeypatch.setattr(budgets, "ACCEPT_SECONDS", 6)       # the parent's ceiling; the child keeps its own 20 s
    rows, why = accept.rows(str(folder), WID, {})
    assert why == "", why
    by = {r["criterion"]: r for r in rows}
    assert by["fast answers"]["status"] == acceptance.MET, by
    assert by["slow answers"]["status"] == acceptance.UNCHECKED and "total of 6 s" in by["slow answers"]["evidence"], by


def test_a_widget_that_catches_exception_cannot_turn_its_timeout_into_unmet(tmp_path, monkeypatch):
    """A generated action wraps its slow call in `except Exception`: the timeout still ends the criterion unchecked
    (`_OutOfTime` is a BaseException), never «unmet»."""
    monkeypatch.setattr(budgets, "CRITERION_SECONDS", 1)
    monkeypatch.setattr("widgets.paths.dir_for", lambda wid: str(tmp_path))
    open(tmp_path / "data.py", "w").close()
    monkeypatch.setattr(acceptance, "read", lambda folder: [{"criterion": "c0", "check": {"action": "a0"}}])

    def swallowing(mod, wid, check):
        try:
            time.sleep(5)
        except Exception:  # noqa: BLE001 — the widget's own catch-all
            return {"status": "unmet", "evidence": "the source failed"}
        return {"status": "met", "evidence": "ok"}
    monkeypatch.setattr(child, "_criterion", swallowing)
    assert child.criteria(WID)["criteria"]["0"]["status"] == "unchecked"


def test_with_no_alarm_a_criterion_runs_unbounded_and_the_total_still_holds(monkeypatch):
    import signal
    monkeypatch.delattr(signal, "SIGALRM")
    assert child._bounded(lambda: "ran", 1) == "ran"
