"""`requirements.json` is judged in its shape by ONE validator (`acceptance.shape`), at its writer and at every verb
that reads it — never first at install (INI-083 N15).

Measured: a draft whose `requirements.json` said `fit: [{req, class, central}]` passed every `check` and was refused
only at `install`. Now the writer verb (`widget requirements`) says a bad shape at once and writes nothing; `check`
and `install` refuse a file in another shape, naming the verb that writes it in its own; a hand-written file in the
right shape is fine. Varied: the measured shape, `fit` out of its values, a non-boolean `central`, no requirement; a
good file by hand and by the verb. Disarm: `check` not reading the shape → the hand-written bad file passes `check`.
"""
from __future__ import annotations

import asyncio
import json
import os
from types import SimpleNamespace

import pytest

from nucleo.cli import worker_api_widget
from widgets import acceptance

GOOD = [{"id": "totals", "what": "monthly totals", "fit": "rails", "central": True, "by": "said request"}]
BAD = [{"fit": [{"req": "totals", "class": "rails", "central": True}]},                  # the measured one
       [{"id": "totals", "fit": "maybe"}],
       [{"id": "totals", "fit": "rails", "central": "yes"}],
       []]


@pytest.fixture
def draft(tmp_path, monkeypatch):
    monkeypatch.setattr(worker_api_widget, "drafts_of", lambda rec: str(tmp_path / "widget"))
    folder = tmp_path / "widget" / "w-expenses"
    folder.mkdir(parents=True)
    rec = SimpleNamespace(uid="", task_id="1")
    return rec, str(folder)


def _run(rec, **payload) -> dict:
    return asyncio.run(worker_api_widget.run(rec, payload))


def _by_hand(folder: str, body) -> None:
    with open(os.path.join(folder, acceptance.REQUIREMENTS), "w", encoding="utf-8") as fh:
        json.dump(body if isinstance(body, dict) else {"requirements": body}, fh)


@pytest.mark.parametrize("bad", BAD)
def test_a_bad_shape_is_refused_by_the_writer_at_once_and_written_by_hand_at_the_next_verb(draft, bad):
    rec, folder = draft
    said = _run(rec, verb="requirements", folder=folder, requirements=bad)
    assert said["ok"] is False and not os.path.exists(os.path.join(folder, acceptance.REQUIREMENTS)), said
    _by_hand(folder, {"requirements": bad} if not isinstance(bad, dict) else {"requirements": [bad]})
    for verb in ("check", "install"):
        got = _run(rec, verb=verb, folder=folder)
        assert got["ok"] is False and "widget requirements" in got["error"], (verb, got)


def test_a_good_shape_is_fine_by_the_verb_and_by_hand(draft):
    rec, folder = draft
    assert _run(rec, verb="requirements", folder=folder, requirements=GOOD)["ok"] is True
    assert acceptance.requirements(folder) == (GOOD, "")
    _by_hand(folder, GOOD)
    assert acceptance.requirements(folder) == (GOOD, "")
