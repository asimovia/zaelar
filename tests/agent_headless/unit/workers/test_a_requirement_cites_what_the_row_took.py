"""What decides at the install door is never a label the worker writes about itself: each requirement carries its
origin, and what the row TOOK as a request must be cited (INI-083 N6-b).

Measured: «voice guidance with the phone locked» was written `central: false` and the door let an impossible core
pass. Now a requirement says `by: said <id>` (his words that started the row, `request`; an answer the door took as a
CHANGE, the manager's verdict; an answer to a question that DECIDES a requirement) or `by: deduced`. What he said is
central by origin, whatever `central` says; a `said` id must be one the row took; and everything the row took must
be cited — a decision is cited by the requirement or criterion it names. A «go on», or a yes to a question that
decides nothing, binds nothing. Citing does not prove content (a loose requirement may cite an exacting sentence):
not covered. Varied: ES and EN requests; said and deduced; a change cited and not; a stray id; a plain answer.
Disarms: `central` read off the label alone → the locked-phone case installs (red); the empty id kept in the cited
set → a change passes as cited by a criterion with no id (red).
"""
from __future__ import annotations

import json
import os

import pytest

from tests.agent_headless.unit.asked_row import fresh

from nucleo.circuit import asker
from widgets import acceptance

LOCKED = {"es": "guía por voz con el móvil bloqueado", "en": "voice guidance with the phone locked"}


def _unfit(tmp_path, reqs: list, answered: dict | None = None) -> str:
    folder = str(tmp_path / "draft")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, acceptance.REQUIREMENTS), "w", encoding="utf-8") as fh:
        json.dump({"requirements": reqs}, fh)
    return acceptance.unfit(folder, answered or {})


@pytest.mark.parametrize("lang", sorted(LOCKED))
def test_what_he_said_is_central_whatever_its_label(tmp_path, lang):
    said = {"id": "locked", "what": LOCKED[lang], "fit": "impossible", "central": False, "by": "said request"}
    assert "central and impossible" in _unfit(tmp_path, [said])
    deduced = {**said, "by": "deduced"}                                  # what the worker deduced keeps its label
    assert _unfit(tmp_path, [{**deduced, "id": "x"}, {"id": "core", "fit": "rails", "by": "said request"}]) == ""


def test_what_the_row_took_must_be_cited_and_a_said_id_must_be_one_it_took(tmp_path):
    core = {"id": "core", "fit": "rails", "by": "said request"}
    took = {"c-1": {"answer": "también los domingos", "changes": True},
            "go": {"answer": "sigue"},                                            # a «go on»: binds nothing
            "d-1": {"answer": "yes", "decides": "core"}}                          # cited by the requirement it names
    assert "not cited" in _unfit(tmp_path, [core], took) and "c-1" in _unfit(tmp_path, [core], took)
    assert _unfit(tmp_path, [core, {"id": "sundays", "fit": "rails", "by": "said c-1"}], took) == ""
    assert "names nothing this row took" in _unfit(tmp_path, [core, {"id": "s", "fit": "rails", "by": "said go"}], took)
    assert "names nothing this row took" in _unfit(tmp_path, [core, {"id": "s", "fit": "rails", "by": "said x-9"}])
    assert "`by`" in _unfit(tmp_path, [{"id": "core", "fit": "rails"}])                         # no origin: its shape


def test_an_answer_the_door_took_as_a_change_is_kept_as_one_on_the_rows_record(monkeypatch):
    fresh("r-1")                                  # its row, in the store the door writes
    from nucleo.circuit import answer_claim
    for aid, question, text, changes in (("c-1", "¿A las 9?", "a las 10", True), ("a-2", "¿Sigo?", "sí", False)):
        asker.ask("r-1", {"ask_id": aid, "question": question})
        _, mine = answer_claim.claim("r-1", aid, channel="words")
        asker.keep("r-1", {**asker.artefact("r-1"), "state": "answered", "answer": text, "changes": changes},
                   by=answer_claim.holder(mine), finish=answer_claim.DONE)
    assert acceptance.taken(asker.answered("r-1")) == {acceptance.REQUEST, "c-1"}


def test_an_empty_id_cites_nothing(tmp_path):
    """R1: a criterion with no id and an answer taken as a change with no `decides` share the empty id; it names
    nothing, so the change is still owed its requirement."""
    folder = tmp_path / "draft"
    os.makedirs(folder)
    (folder / acceptance.FILE).write_text(json.dumps({"criteria": [{"text": "it shows the route"}]}))
    took = {"c-1": {"answer": "and on Sundays", "changes": True}}
    assert "c-1" in _unfit(tmp_path, [{"id": "core", "fit": "rails", "by": "said request"}], took)
