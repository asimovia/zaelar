"""INI-083 N3: his yes to an install is spent only on a draft the door has checked green, and installs THAT revision.

Pass 2 of the navigation fire test: the consent was asked BEFORE the door's check; the check then failed (60 s), the
consent was asked again, three times, and nothing was installed. Now the engine checks first and keeps the report on
the row with the revision checked (`worker_api_widget.CHECKED_SLOT`; the worker never supplies it). A red draft is
refused without a question; a green one that reads his data asks once; his yes (the retained act, run again) installs
that revision with that report without checking again; a draft changed after its check is checked and asked again.

Varied: install straight away and check-then-install; a red and a green draft; a draft edited between the question and
the yes; a check past its window; no row at all (it asks); a widget that reads nothing of his (no question at all); a
green draft that carries his data (pass 4: two yeses spent before the copy door refused) — refused, never asked, on
both paths. Disarms: drop the green-check gate in `worker_policy._install_asks` → the question comes before the check
(red); `install.refusal` without the draft's part (`drafted`) → he is asked about a draft the door then refuses (red);
`checked_green` without the copy verdict kept with the check → the pass runs on the voice loop (red).
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.cli import worker_api_widget, worker_policy
from widgets import access, check, paths
from tests.browser.unit.widgets.test_a_draft_becomes_a_widget_only_through_the_install_door import (  # noqa: F401
    _COUNTS, WID, _fill, task)


@pytest.fixture
def asks(task, monkeypatch):
    """A draft that reads his contacts: installing it asks him. Questions and checks are counted."""
    seen = {"asked": [], "checks": 0}
    monkeypatch.setattr(access, "asks", lambda folder: {"widget": WID, "reads": ["contacts.read"], "hosts": []})
    real = check.run

    def counted(*a, **k):
        seen["checks"] += 1
        return real(*a, **k)
    monkeypatch.setattr(check, "run", counted)
    monkeypatch.setattr("nucleo.request.consent_ask.ask_consent",
                        lambda q_, action, payload, question, rec=None: seen["asked"].append(payload) or ("row", "c1"))
    return seen


def _act(rec, **payload) -> dict:
    """One worker act as `_one_act` runs it: the policy (with its row), then the act or the question."""
    if worker_policy.classify_act("widget_build", payload, rec) == worker_policy.CONFIRM:
        return {"status": "pending", "by": "policy"}
    return asyncio.run(worker_api_widget.run(rec, payload))


def _yes(rec, **payload) -> dict:
    """His yes runs the retained act: the act itself, no policy (`worker_api_retained._run_retained`)."""
    return asyncio.run(worker_api_widget.run(rec, payload))


def test_a_red_draft_is_refused_and_he_is_never_asked(task, asks):
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [dict(_COUNTS, check={**_COUNTS["check"], "is": "5"})])
    for _ in range(2):
        res = _act(task, verb="install", folder=folder)
        assert res["ok"] is False and "nothing was installed" in res["error"], res
    assert asks["asked"] == [] and paths.dir_for(WID) is None


@pytest.mark.parametrize("first", ["install", "check"])
def test_a_green_draft_asks_once_and_his_yes_installs_that_revision_unchecked(task, asks, first):
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    got = _act(task, verb=first, folder=folder)
    if first == "check":
        assert got["ok"] is True and asks["asked"] == []
        got = _act(task, verb="install", folder=folder)
        assert got == {"status": "pending", "by": "policy"}, got           # asked by the policy, on the kept green
    else:
        assert got["status"] == "pending" and len(asks["asked"]) == 1          # checked, THEN asked
    assert asks["checks"] == 1 and paths.dir_for(WID) is None
    done = _yes(task, verb="install", folder=folder)
    assert done["ok"] is True and paths.dir_for(WID) and asks["checks"] == 1, done   # not checked again


def test_a_draft_changed_after_its_check_is_checked_and_asked_again(task, asks):
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    assert _act(task, verb="install", folder=folder)["status"] == "pending"
    _fill(folder, [_COUNTS], title="Door zz edited")                       # edited between the question and his yes
    again = _yes(task, verb="install", folder=folder)
    assert again["status"] == "pending" and len(asks["asked"]) == 2 and asks["checks"] == 2, again
    assert paths.dir_for(WID) is None


def test_a_widget_that_reads_nothing_of_his_installs_without_a_question(task, asks, monkeypatch):
    monkeypatch.setattr(access, "asks", lambda folder: {})
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    assert _act(task, verb="install", folder=folder)["ok"] is True and asks["asked"] == [] and asks["checks"] == 1


def test_a_kept_check_past_its_window_is_checked_and_asked_again(task, asks, monkeypatch):
    """M1: a check stands `CHECKED_KEPT_S`; past it his data may have moved, so his yes is not spent on it."""
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    assert _act(task, verb="install", folder=folder)["status"] == "pending"
    import time as _time
    later = _time.time() + worker_api_widget.CHECKED_KEPT_S + 1
    monkeypatch.setattr(worker_api_widget.time, "time", lambda: later)
    again = _yes(task, verb="install", folder=folder)
    assert again["status"] == "pending" and asks["checks"] == 2 and len(asks["asked"]) == 2, again
    assert paths.dir_for(WID) is None


def test_with_no_row_to_read_a_check_from_the_install_asks(task, asks):
    """M2: no row, no kept check — the policy asks rather than letting the install through unasked."""
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    assert worker_policy._install_asks({"verb": "install", "folder": folder}, None)["reads"] == ["contacts.read"]


@pytest.mark.parametrize("first", ["install", "check"])
def test_a_green_draft_that_carries_his_data_is_refused_before_he_is_asked(task, asks, first, monkeypatch):
    """INI-083 N3-rest: the copy door is part of the verdict that decides whether he is asked (`install.refusal`)."""
    copy = "data.py:3 carries his data from contactos: a widget shows his data by reading it — nothing was installed"
    monkeypatch.setattr("widgets.his_data.copied", lambda folder, budget_s=None: (copy, False))
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    if first == "check":
        assert _act(task, verb="check", folder=folder)["ok"] is True
    for _ in range(2):
        res = _act(task, verb="install", folder=folder)
        assert res.get("ok") is False and "carries his data" in res["error"], res
    assert asks["asked"] == [] and paths.dir_for(WID) is None


def test_the_copy_pass_runs_with_the_check_never_on_the_reads_before_his_question(task, asks, monkeypatch):
    """#621 R1: the copy pass takes seconds; it runs in the thread that checks and is kept with that revision's check,
    so `checked_green` and the read before the question never run it on the voice loop. The install re-reads it."""
    from widgets import his_data
    passes, real = [], his_data.copied
    monkeypatch.setattr(his_data, "copied", lambda folder, budget_s=None: passes.append(folder) or real(folder, budget_s))
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    assert _act(task, verb="install", folder=folder)["status"] == "pending" and len(passes) == 1
    assert worker_api_widget.checked_green(task, folder) is True and len(passes) == 1
    assert _yes(task, verb="install", folder=folder)["ok"] is True and len(passes) == 2      # the install re-reads it


def test_a_kept_green_check_whose_requirements_no_longer_fit_is_never_put_to_him(task, asks, monkeypatch):
    """The `unfit` part through the policy path: checked green, then the draft no longer says how what he asked fits."""
    from widgets import acceptance
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    assert _act(task, verb="check", folder=folder)["ok"] is True
    monkeypatch.setattr(acceptance, "unfit", lambda folder, answered: "requirement r1 is central and impossible today")
    assert worker_api_widget.checked_green(task, folder) is False
    res = _act(task, verb="install", folder=folder)
    assert res.get("ok") is False and "impossible today" in res["error"] and asks["asked"] == [], res
    assert paths.dir_for(WID) is None


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_draft_by_slices_with_slice_2_not_met_that_carries_his_data_is_refused_never_asked(task, asks, lang,
                                                                                             monkeypatch):
    """#621 R2: slice 1 green, slice 2 not met — the check's `ok` is false, yet the draft installs its green slices
    (D6). The copy verdict kept only for an ok check was "", so he was asked and the install refused after his yes.
    Disarm: the copy pass back under `report["ok"]` → he is asked → red."""
    from tests.browser.unit.widgets.test_a_build_installs_its_green_slices import _criteria
    copy = "data.py:3 carries his data from contactos: a widget shows his data by reading it — nothing was installed"
    monkeypatch.setattr("widgets.his_data.copied", lambda folder, budget_s=None: (copy, False))
    folder = _act(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, _criteria(lang))
    res = _act(task, verb="install", folder=folder)
    assert res.get("ok") is False and "carries his data" in res["error"], res
    assert asks["asked"] == [] and paths.dir_for(WID) is None
