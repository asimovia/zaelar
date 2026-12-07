"""INI-083 D6: every build is slices. Pass 1 of the navigation fire test built a complex widget in ONE cut — a plan of
six generic steps, nothing installed until the end. Now each criterion names the slice that makes it true (`slice`)
and its own `id`; a slice carries at most `budgets.SLICE_CRITERIA` criteria; the install door puts in the catalog the
slices green together with every earlier one, and what a later slice does not do yet stays in the installed file as
not met — the row's ending reads it there (H4).

Varied: ES and EN criteria; slice 1 green with slice 2 not yet, slice 1 not green, a file without ids or slices, a
slice over its budget, a gap between slices; a met criterion dropped or no longer met (refused: what is installed never
goes down); a widget installed before slices (it still reads, its next draft says what to add, and installs once
without the comparison, saying so).
"""
from __future__ import annotations

import json
import os

import pytest

from tests.browser.unit.widgets.test_a_draft_becomes_a_widget_only_through_the_install_door import (  # noqa: F401
    WID, _asked, _do, _fill, task)
from widgets import acceptance, paths
from widgets.check import budgets

SAID = {"es": ("añadir una nota la cuenta", "con cinco notas lo dice"),
        "en": ("adding a note counts it", "with five notes it says so")}


def _criteria(lang: str, first_holds: bool = True) -> list[dict]:
    one, two = SAID[lang]
    return [{"id": "counts", "slice": 1, "criterion": one,
             "check": {"action": "add", "payload": {"text": "milk"}, "field": "count", "is": "1" if first_holds else "9"}},
            {"id": "five", "slice": 2, "criterion": two, "check": {"field": "count", "is": "5"}}]


@pytest.mark.parametrize("lang", sorted(SAID))
def test_slice_1_green_installs_and_slice_2_stays_not_met_for_the_ending(task, lang, monkeypatch):
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, _criteria(lang))
    done = _do(task, verb="install", folder=folder)
    assert done["ok"] is True and done["result"]["slices_installed"] == "1/2", done
    said = json.load(open(os.path.join(paths.dir_for(WID), "acceptance.json"), encoding="utf-8"))["criteria"]
    assert [(c["id"], c["status"]) for c in said] == [("counts", "met"), ("five", "unmet")]
    from nucleo.circuit import ending, ledger
    kept = {}
    monkeypatch.setattr(ledger, "store", lambda: type("S", (), {"artifact_put": lambda _s, uid, k, v: kept.update(v)})())
    ending.keep("u1", "failed", None, acceptance.done_when(WID), "", "owner", 0)
    assert [c.get("rows") for c in kept["clauses"] if "rows" in c] == [[SAID[lang][1]]], "the ending names what is left"


@pytest.mark.parametrize("lang", sorted(SAID))
def test_slice_1_not_green_installs_nothing(task, lang):
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, _criteria(lang, first_holds=False))
    refused = _do(task, verb="install", folder=folder)
    assert refused["ok"] is False and "slice 1 is not green" in refused["error"] and paths.dir_for(WID) is None


@pytest.mark.parametrize("bad, says", [
    ({"id": ""}, "its own `id`"),
    ({"slice": None}, "names the `slice`"),
    ({"slice": 3}, "no gap"),
])
def test_a_file_whose_slices_are_not_said_is_refused(tmp_path, bad, says):
    folder = tmp_path / "zzslices"
    folder.mkdir()
    rows = _criteria("en")
    rows[1].update(bad)
    (folder / acceptance.FILE).write_text(json.dumps({"criteria": rows}), encoding="utf-8")
    assert says in (acceptance.problem(str(folder)) or "")


def test_a_slice_over_its_budget_is_refused(tmp_path):
    folder = tmp_path / "zzslices"
    folder.mkdir()
    rows = [{"id": f"c{n}", "slice": 1, "criterion": f"c{n}", "check": {"field": "count"}}
            for n in range(budgets.SLICE_CRITERIA + 1)]
    (folder / acceptance.FILE).write_text(json.dumps({"criteria": rows}), encoding="utf-8")
    assert f"a slice is at most {budgets.SLICE_CRITERIA}" in (acceptance.problem(str(folder)) or "")


@pytest.mark.parametrize("lang", sorted(SAID))
def test_what_is_installed_never_goes_down(task, lang):
    first = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(first, _criteria(lang))
    assert _do(task, verb="install", folder=first)["ok"] is True                         # `counts` met, installed
    one, _ = SAID[lang]
    added = {"id": "added", "slice": 1, "criterion": one,
             "check": {"action": "add", "payload": {"text": "eggs"}, "field": "count", "is": "1"}}
    dropped = [added]                                                                     # `counts` is gone
    slipped = [added, {**_criteria(lang, first_holds=False)[0], "slice": 2}]             # `counts` is there, not met
    for criteria in (dropped, slipped):
        _fill(first, criteria)
        refused = _do(task, verb="install", folder=first)
        assert refused["ok"] is False and "never goes down: counts" in refused["error"], refused


def test_a_widget_installed_before_slices_still_reads_and_its_next_draft_says_what_to_add(task):
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, _criteria("en"))
    assert _do(task, verb="install", folder=folder)["ok"] is True
    p = os.path.join(paths.dir_for(WID), acceptance.FILE)
    legacy = [{k: v for k, v in c.items() if k not in ("id", "slice")} for c in json.load(open(p, encoding="utf-8"))["criteria"]]
    json.dump({"criteria": legacy}, open(p, "w", encoding="utf-8"))                       # made before slices
    from nucleo.circuit import verify
    assert [r["status"] for r in acceptance.rows(WID)] == ["met", "unmet"]
    assert verify.check(acceptance.done_when(WID)["all"][0]) is True                    # its end state still reads
    from widgets import install
    again = install.draft(WID, os.path.join(os.path.dirname(folder), "next"))["folder"]
    _asked(again)
    refused = install.install(again)
    assert refused["ok"] is False and "its own `id`" in "\n".join(refused["report"]), refused   # what to add, said
    _fill(again, _criteria("en"))
    done = install.install(again)
    assert done["ok"] is True and "not compared this once" in done["note"], done        # nothing to compare by


def _installed_then_dropped(task, lang) -> str:
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, _criteria(lang))
    assert _do(task, verb="install", folder=folder)["ok"] is True                        # `counts` met, installed
    one, _ = SAID[lang]
    _fill(folder, [{"id": "added", "slice": 1, "criterion": one,
                    "check": {"action": "add", "payload": {"text": "eggs"}, "field": "count", "is": "1"}}])
    return folder                                                                        # the next draft drops `counts`


@pytest.mark.parametrize("lang", sorted(SAID))
def test_a_draft_that_loses_a_criterion_is_refused_before_his_question(task, lang, monkeypatch):
    """INI-083 N3: «never goes down» was read only after his yes — he was asked to install a draft the door then
    refused. It is part of the door's one verdict (`install.refusal`), read before the question and again under the lock."""
    from nucleo.cli import worker_api_widget
    from nucleo.request import consent_ask
    from widgets import access
    folder = _installed_then_dropped(task, lang)
    asked = []
    monkeypatch.setattr(access, "asks", lambda _f: True)                                # a build he is asked about
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: asked.append(a) or ("", "c1"))
    import asyncio
    refused = asyncio.run(worker_api_widget.run(task, {"verb": "install", "folder": folder}))   # past the policy
    assert refused["ok"] is False and "never goes down: counts" in refused["error"] and asked == [], refused
    assert "ask --decides counts" in refused["error"], "the refusal names the one way to retire it"
    assert worker_api_widget.checked_green(task, folder) is False


@pytest.mark.parametrize("lang", sorted(SAID))
def test_only_his_yes_to_the_question_that_declares_it_retires_a_criterion(task, lang, monkeypatch):
    from nucleo.circuit import asker
    folder = _installed_then_dropped(task, lang)
    for record in ({"a1": {"decides": "counts", "declined": True}},                     # his no
                   {"a1": {"decides": "five"}},                                          # a yes about another one
                   {"a1": {"question": "drop counts?", "answer": "yes"}}):               # a yes no question declares
        monkeypatch.setattr(asker, "answered", lambda uid, r=record: r)
        refused = _do(task, verb="install", folder=folder)
        assert refused["ok"] is False and "never goes down: counts" in refused["error"], (record, refused)
    monkeypatch.setattr(asker, "answered", lambda uid: {"a1": {"decides": "nothing-known"}})   # names no criterion
    assert "not cited by any requirement: a1" in _do(task, verb="install", folder=folder)["error"]
    monkeypatch.setattr(asker, "answered", lambda uid: {"a1": {"decides": "counts"}})   # INI-083: retiring a criterion
    assert _do(task, verb="install", folder=folder)["ok"] is True                       # of the widget he has cites it
