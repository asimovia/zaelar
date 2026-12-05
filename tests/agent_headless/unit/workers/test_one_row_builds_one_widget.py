"""One row builds one widget: a build still parked on its start question is already that widget's row."""
from __future__ import annotations

from nucleo.dispatch import confirm


def test_a_build_parked_on_its_start_question_is_already_that_widgets_row(monkeypatch):
    waits = {"uid": "41", "task_id": "offer:1", "context": {"kind": "code", confirm.WIDGET: "run-tracker"}}
    monkeypatch.setattr(confirm, "parked", lambda: [waits])
    assert confirm.building("run-tracker") == "41"
    assert confirm.building("weather") == "" and confirm.building("") == ""
