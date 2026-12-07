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


@pytest.mark.parametrize("what", ["live traffic on the map", "el tráfico en directo en el mapa"])   # EN and ES
def test_a_central_impossible_requirement_owes_its_question_at_the_writer_before_anything_is_built(draft, monkeypatch,
                                                                                                  what):
    """INI-083 F2-EN: the question a central requirement impossible today owes came only at `check`/`install`, after
    the draft was built (pass 5). The writer is the earliest door: it says at once what it owes (`ask --decides <id>`),
    and `check` refuses with the SAME `acceptance.unfit`, never a copy. A non-central one asks nothing; once HIS yes on
    this row decides it, nothing is owed. Disarm: the writer not reading `undecided` → no `owes` (red)."""
    from nucleo.circuit import asker
    rec, folder = draft
    reqs = [{"id": "traffic", "what": what, "fit": "impossible", "central": True, "by": "said request"},
            {"id": "colours", "what": what, "fit": "impossible", "central": False, "by": "deduced"}]
    got = _run(rec, verb="requirements", folder=folder, requirements=reqs)
    assert got["ok"] is True and got["result"]["owes"] == ["ask --decides traffic"], got
    checked = _run(rec, verb="check", folder=folder)
    assert checked["ok"] is False and checked["error"] == acceptance.unfit(folder, {}), checked
    reqs[0]["decided"] = "a-1"
    monkeypatch.setattr(asker, "answered", lambda uid: {"a-1": {"decides": "traffic"}})
    got = _run(rec, verb="requirements", folder=folder, requirements=reqs)
    assert got["ok"] is True and "owes" not in got["result"], got
