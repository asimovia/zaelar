"""V2-980-T11 — the agenda refuses an act it does not know.

Before, an unknown name fell to «just recompute»: the agenda saved, answered with no error, and the caller took it as
done. Once an act is renamed, an old name sent by anyone but the agenda's own Python callers would then remove nothing
and be read as removed."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)


def test_an_unknown_act_is_refused_and_nothing_is_written():
    from widgets import store
    from widgets.agenda import data as agenda
    agenda.apply_action("add_task", {"title": "Pan"})
    before = store.load("agenda", {})
    r = agenda.apply_action("cancel_the_thing", {"title": "Pan"})
    assert r.get("ok") is False and r.get("error") == "unknown_action", r
    assert "cancel_the_thing" in str(r)
    assert store.load("agenda", {}) == before, "an act it does not know writes nothing"


def test_replan_still_recomputes():
    from widgets.agenda import data as agenda
    assert agenda.apply_action("replan", {}).get("ok") is not False
