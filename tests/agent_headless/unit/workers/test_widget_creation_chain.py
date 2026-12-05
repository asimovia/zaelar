"""V2-139 (`build-workout-tracker-widget`) — a task that builds a widget is a WORKER's: picked by the datum its row was
born with (`kind: code` and the widget it builds), never by the words of the request. The rest of the chain — the
draft, the check and the install door — has its own files (`test_building_a_widget_is_a_playbook_of_the_worker.py`,
`test_a_draft_becomes_a_widget_only_through_the_install_door.py`)."""
from __future__ import annotations

import pytest

from nucleo.workers.base import WorkerSpec
from nucleo.workers.providers import registry

ASK = "Móntame un widget para ir apuntando mis entrenamientos, con el día y qué hice."


@pytest.mark.parametrize("ask", [
    ASK,
    "móntame un panel de entrenamientos",
    "créame un widget para mis gastos",
])
def test_a_widget_build_runs_on_the_worker_and_follows_the_widget_playbook(ask, monkeypatch):
    from nucleo.workers.prompts import playbook
    monkeypatch.delenv("WORKER_BACKEND", raising=False)
    spec = WorkerSpec(task_id="T-chain", kind="code", env={"ZAELAR_TASK_REQUEST": ask})
    assert registry.get_backend(spec).name == registry.get_backend(WorkerSpec(task_id="T", kind="generic")).name
    assert playbook.which(kind="code", context={"widget": "gastos"}, request=ask) == playbook.WIDGET
    assert playbook.which(kind="code", context={}, request=ask) == playbook.ERRAND, "its words pick nothing"
    assert playbook.which(kind="generic", context={"widget": "gastos"}, request=ask) == playbook.ERRAND
