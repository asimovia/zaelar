"""V2-780 — tests diagnose, a developer fixes: every red is written as ONE task in ONE initiative.

Operator, 2026-10-02: «los tests están ahí para diagnosticar y evaluar» — mark it, keep the incident, and a
developer drains them one by one. These pin the inbox's contract: one task per key, a repeat appends instead
of duplicating, a red after `done` is a NEW task (a regression), and the sweep files without ever fixing.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[3]
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from tests import _project  # noqa: E402
from tests import incidents  # noqa: E402
from tests import watchdog as W  # noqa: E402


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    """A scratch project holding one task of another module, so numbering has to be global."""
    root = _project.scratch(tmp_path)
    monkeypatch.setattr(incidents, "PROJECT", root)
    incidents._call("new", "task", "id=T600", "title=someone else's", "module=nucleo")
    return root


def _tester_tasks() -> list[dict]:
    return incidents._call("query", "task", "module=tester")["results"]


def _file(key="test:tests/x/test_a.py::test_b", symptom="AssertionError: 2 != 3"):
    return incidents.file(key, title="Red: test_b", kind="unknown", symptom=symptom,
                          reproduce="pytest tests/x/test_a.py::test_b", evidence="sweep at abc")


def test_the_first_red_opens_one_task_in_the_inbox_initiative(inbox):
    res = _file()
    assert res["created"] and res["task"] == "T601", "numbering is GLOBAL across modules"
    row = incidents._call("show", "T601")
    assert (row["module"], row["initiative"], row["status"]) == ("tester", "V2-780", "backlog")
    assert row["extra"]["key"] == "test:tests/x/test_a.py::test_b"
    for must in ("## Symptom", "## Reproduce", "## Evidence", "## Diagnosis", "## Kind", "## Done when"):
        assert must in row["body"], must


def test_the_same_red_again_is_an_occurrence_not_a_duplicate(inbox):
    first = _file()["task"]
    again = _file(symptom="AssertionError: 2 != 4")
    assert not again["created"] and again["task"] == first
    assert len(_tester_tasks()) == 1
    assert "## Occurrences" in incidents.body(first) and "2 != 4" in incidents.body(first)


def test_a_red_after_the_fix_is_a_NEW_regression_task(inbox):
    first = _file()["task"]
    incidents._call("set", first, "status=done")
    second = _file()
    assert second["created"] and second["task"] != first
    assert "Regression" in incidents.body(second["task"]) and first in incidents.body(second["task"])


def test_the_sweep_files_reds_and_hangs_and_never_touches_anything_else(inbox, tmp_path):
    results = [
        {"target": "tests/x", "verdict": "failed", "failures": [{"node": "tests/x/test_a.py::test_b",
                                                                  "why": "test_a.py:3: AssertionError"}]},
        {"target": "tests/y", "verdict": "hung", "hung_at": "tests/y/test_c.py::test_d", "stack": ["File …"]},
        {"target": "tests/z", "verdict": "ok", "failures": []},
    ]
    filed = W.file_incidents(results, tmp_path / "report.json")
    assert [f["node"] for f in filed] == ["tests/x/test_a.py::test_b", "tests/y/test_c.py::test_d"]
    titles = sorted(t["title"] for t in _tester_tasks())
    assert len(titles) == 2 and any(t.startswith("Hangs") for t in titles)


def test_without_the_notes_filing_is_a_no_op(tmp_path, monkeypatch):
    """A public clone has no project notes: the sweep must still run, and say it filed nothing."""
    monkeypatch.setattr(incidents, "PROJECT", tmp_path)
    assert "skipped" in _file() and incidents.find("anything") == []


def test_the_chunk_names_each_red_test_and_why():
    tail = ["/abs/engine/tests/x/test_a.py:12: AssertionError: 2 != 3",
            "=========================== short test summary info ============================",
            "FAILED tests/x/test_a.py::test_b - AssertionError: 2 != 3",
            "ERROR tests/x/test_e.py",
            "1 failed, 1 error, 4 passed in 0.2s"]
    got = W.Chunk._failures(tail)
    assert [g["node"] for g in got] == ["tests/x/test_a.py::test_b", "tests/x/test_e.py"]
    assert "2 != 3" in got[0]["why"]
