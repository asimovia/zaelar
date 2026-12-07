"""INI-083 N6: a widget whose CENTRAL requirement is impossible today is installed only on his answer about the substitute,
named by its id — never on whether the model happened to ask (pass 2: GLM asked, Claude did not).

The draft states what it was asked in `requirements.json`, with how each requirement fits (`rails`, `degraded`,
`impossible`); a central one that is impossible names in `decided` the `ask_id` of his answer. The install door
(`acceptance.unfit`, read by `install.install` and by the worker's act before any check or question) holds it to that:
the id must be a question of THIS row that he ANSWERED — the row's record, which `circuit.asker.keep` files for every
answered question and a later question never overwrites. A draft with no `requirements.json` is refused: it says
nothing the door could hold it to (the generic row of N1 is held like any other). The file never reaches the catalog,
so the next build of the same widget states its own.

Varied: no file; an unknown `fit`; central impossible with no `decided`, with an id the worker wrote, with an id of
ANOTHER row, with an id asked here and not answered, and answered here (installs); impossible but not central and
degraded (install); answered, then a later question on the row (still on the record); no row at all (refused).
Disarms: no `unfit` in `install` -> the no-row case red; any `decided` accepted -> the written-id case red;
`keep` not filing the answer -> the answered case red.
"""
from __future__ import annotations

import json
import os
import types

import pytest

from nucleo.circuit import asker
from widgets import acceptance, install, paths
from tests.browser.unit.widgets.test_a_draft_becomes_a_widget_only_through_the_install_door import (  # noqa: F401
    _COUNTS, WID, _do, _fill, task)


@pytest.fixture
def store(monkeypatch):
    """The rows' artefacts: one dict, so what `asker.keep` files is what the door reads."""
    kept: dict = {}
    fake = types.SimpleNamespace(artifact_put=lambda uid, slot, v: kept.__setitem__((uid, slot), v),
                                 artifact_get=lambda uid, slot: kept.get((uid, slot)))
    monkeypatch.setattr("nucleo.circuit.ledger.store", lambda: fake)
    return kept


def _asked(folder: str, *reqs: dict) -> None:
    with open(os.path.join(folder, acceptance.REQUIREMENTS), "w", encoding="utf-8") as fh:
        json.dump({"requirements": list(reqs)}, fh)


def _answer(uid: str, ask_id: str, answer: str = "") -> None:
    """A question of row `uid` that decides the live-traffic requirement (F1), kept as asker.ask keeps it; answered
    when `answer`."""
    asker.keep(uid, {"ask_id": ask_id, "question": "the substitute instead?", "state": "answered" if answer else "pending",
                     "answer": answer, "decides": "live-traffic"})


_LIVE = {"id": "live-traffic", "what": "live traffic on the route", "fit": "impossible", "central": True,
         "by": "said request"}


def _draft(task) -> str:
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS])
    return folder


def test_a_draft_that_says_nothing_of_what_it_was_asked_is_refused(task, store):
    folder = _draft(task)
    os.remove(os.path.join(folder, acceptance.REQUIREMENTS))
    res = _do(task, verb="install", folder=folder)
    assert res["ok"] is False and acceptance.REQUIREMENTS in res["error"] and paths.dir_for(WID) is None
    _asked(folder, {"id": "x", "what": "…", "fit": "maybe"})
    assert "`fit` is one of" in _do(task, verb="install", folder=folder)["error"]


@pytest.mark.parametrize("decided", ["", "a-the-worker-wrote", "a-other-row", "a-asked-not-answered"])
def test_a_central_impossible_requirement_without_his_answer_on_this_row_is_refused(task, store, decided):
    _answer("u-other", "a-other-row", "yes, the substitute")
    _answer(task.uid, "a-asked-not-answered")
    folder = _draft(task)
    _asked(folder, {**_LIVE, "decided": decided})
    res = _do(task, verb="install", folder=folder)
    assert res["ok"] is False and "central and impossible" in res["error"] and paths.dir_for(WID) is None, res


def test_his_answer_on_this_row_installs_it_and_survives_a_later_question(task, store):
    _answer(task.uid, "a-substitute", "yes, the timetable will do")
    asker.keep(task.uid, {"ask_id": "a-later", "question": "which colour?", "state": "pending"})   # the slot moves on
    folder = _draft(task)
    _asked(folder, {**_LIVE, "decided": "a-substitute"}, {"id": "map", "what": "a map", "fit": "degraded", "by": "deduced"},
           {"id": "share", "what": "share it", "fit": "impossible", "by": "deduced"})                          # not central
    res = _do(task, verb="install", folder=folder)
    assert res["ok"] is True, res
    assert not os.path.exists(os.path.join(paths.dir_for(WID), acceptance.REQUIREMENTS)), "a draft's, never the catalog's"


def test_with_no_row_a_central_impossible_requirement_is_never_installed(task, store):
    folder = _draft(task)
    _asked(folder, {**_LIVE, "decided": "a-substitute"})
    res = install.install(folder)
    assert res["ok"] is False and "central and impossible" in res["error"] and paths.dir_for(WID) is None
