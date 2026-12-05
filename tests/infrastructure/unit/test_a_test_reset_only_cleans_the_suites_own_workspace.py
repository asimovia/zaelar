"""A reset the suite runs before every test deletes only inside the temp workspace the root conftest created for this
run (`ZAELAR_TEST_WORKSPACE`), never in one a runner pointed `ZAELAR_WORKSPACE` at (#567, Advisor X1): a run against a
real workspace kept its daemon only by luck.

Disarm: `_in_the_suites_workspace` → True and the real-workspace case goes red."""
from __future__ import annotations

import os
from pathlib import Path

from tests.conftest import _in_the_suites_workspace


def test_the_suite_runs_in_the_workspace_it_made_and_may_clean_it():
    from nucleo import workspace
    made = os.environ.get("ZAELAR_TEST_WORKSPACE", "")
    assert made and Path(made).name.startswith("zaelar-test-workspace-")
    assert _in_the_suites_workspace(workspace.root())


def test_a_workspace_a_runner_pointed_at_is_never_cleaned(tmp_path, monkeypatch):
    assert not _in_the_suites_workspace(tmp_path)
    monkeypatch.delenv("ZAELAR_TEST_WORKSPACE")
    assert not _in_the_suites_workspace(tmp_path)
