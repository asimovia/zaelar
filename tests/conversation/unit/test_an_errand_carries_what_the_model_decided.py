"""An errand the manager starts carries what the model decided about it (node 13.135, INI-078 F2 F5): the old turn's
brief gave it its kind, its consent class, its surface and the act it starts with, and the manager has no brief — so
`start_task` declares them, their choices read from the modules that own them (never copied), and the errand's
context carries them at the model's word, with his words; the worker's first step is the declared action it named; a
widget the model orders built starts with no «shall I?» (C4: a sure order), a changed one as a change that asks once."""
from __future__ import annotations

from nucleo.conversation_host import acts, acts_life, acts_tasks, routing


def test_start_tasks_choices_are_the_owners_and_the_errand_carries_the_models_reading(monkeypatch):
    from nucleo.acts import errand
    from nucleo.request import kind
    from nucleo import surfaces
    schema = next(t for t in acts.catalog() if t.name == "start_task").schema["properties"]
    assert schema["kind"]["enum"] == [k for k, _ in kind._KINDS]
    assert schema["class"]["enum"] == [c for c, _ in errand._CLASSES]
    assert schema["surface"]["enum"] == list(surfaces._QUESTION["criteria"])
    born = {}
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: born.update(context) or 5)
    monkeypatch.setitem(routing._last, "said", "w_book me a table and pay the deposit")
    monkeypatch.setattr(acts_tasks, "_worker_may", lambda wid, act: True)        # an act its worker may run
    acts_tasks.run("start", {"request": "w_book", "kind": kind.WEB, "class": "sends_for_him", "surface": surfaces.ITEM,
                             "widget": "w_agenda", "action": "w_add"})      # a class that starts unasked: it is born now
    assert kind.kind_of(born[kind.KEY]) == "web" and born["errand_class"] == {"choice": "sends_for_him", "confidence": 1.0}
    assert born["surface"] == surfaces.ITEM and born["first_act"] == {"widget": "w_agenda", "action": "w_add"}
    assert born["heard"] == "w_book me a table and pay the deposit"


def test_the_workers_first_step_is_the_declared_action_the_model_named(monkeypatch):
    from nucleo.acts import payload_fill
    from nucleo.acts import frontend
    from nucleo.workers.prompts import first_act
    monkeypatch.setattr(frontend, "declared_actions", lambda base: {"w_add": {}} if base == "w_agenda" else {})
    monkeypatch.setattr(payload_fill, "_payload_spec", lambda wid, act: {"w_title": "w_what"})
    named = {"first_act": {"widget": "w_agenda", "action": "w_add"}}
    assert first_act.identified(None, named) == ("w_agenda", "w_add", {"w_title": "w_what"})
    assert first_act.identified(None, {"first_act": {"widget": "w_agenda", "action": "w_invented"}})[0] == ""


def test_a_widget_the_model_orders_built_is_a_sure_order(monkeypatch):
    from nucleo.acts import errand
    from nucleo.request import kind
    from nucleo.conversation_host import routing
    monkeypatch.setitem(routing._last, "said", "w_build me a tracker")  # his order of this turn (the reader: `asked`)
    born = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: born.append(context) or 9)
    monkeypatch.setattr(acts_life, "_one_of_his", lambda request: "")
    acts_tasks.run("start", {"request": "w_a_tracker", "kind": kind.BUILD, "class": "none"})
    acts_tasks.run("start", {"request": "w_my_tracker", "kind": kind.CHANGE, "class": "none"})
    assert [kind.code_change(c[kind.KEY]) for c in born] == ["create", "modify"]
    assert kind.sure_order(born[0]) and not kind.sure_order({kind.KEY: born[0][kind.KEY]})
    assert kind.sure_order(born[1]), "a change he asked for (read so by `request/asked`) is his sure order; else 13.212"


def test_a_widget_build_is_a_task_born_with_its_widget_and_one_row_builds_it(monkeypatch):
    """The build's row carries the widget it builds (`kind: code`, `widget`): the datum its playbook, folder and end
    state follow. Asked as a task of that kind, it goes through the same door; while a row builds it, his words about
    it are handed to that row and no second one opens."""
    from nucleo.acts import errand
    from nucleo.dispatch import confirm
    from nucleo.request import kind
    from nucleo.workers.prompts import playbook
    monkeypatch.setitem(routing._last, "said", "w_build me a tracker")
    born, handed = [], []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: born.append(context) or 9)
    monkeypatch.setattr(acts_life, "_one_of_his", lambda request: "")
    monkeypatch.setattr(confirm, "building", lambda wid: "")
    acts_tasks.run("start", {"request": "w_a tracker of my runs", "kind": kind.BUILD, "widget": "Run Tracker"})
    acts_tasks.run("start", {"request": "w_a tracker of my runs", "kind": kind.BUILD, "widget": "run tracker"})
    assert [c["widget"] for c in born] == ["run-tracker", "run-tracker"] and all(c["kind"] == "code" for c in born)
    assert playbook.which(kind="code", context=born[0]) == playbook.WIDGET
    monkeypatch.setattr(confirm, "building", lambda wid: "errand:7" if wid == "run-tracker" else "")
    monkeypatch.setattr(acts_tasks, "_say_one", lambda which, args: handed.append((which, args["text"])) or acts.ToolResult("ok", {}))
    acts_tasks.run("start", {"request": "w_and add the pace", "kind": kind.CHANGE, "widget": "run tracker"})
    acts_tasks.run("start", {"request": "w_and the heart rate", "kind": kind.BUILD, "widget": "run tracker"})
    assert handed == [("errand:7", "w_and add the pace"), ("errand:7", "w_and the heart rate")] and len(born) == 2
    assert "widget" not in acts_tasks.errand_context({"request": "w_my daemon project", "kind": kind.CHANGE}), "not a widget"


def test_the_widget_a_row_builds_is_a_fact_of_the_row(monkeypatch):
    from nucleo.dispatch import confirm
    kept = {}
    monkeypatch.setattr(confirm, "confirmed_on_row", lambda uid, by="yes", **k: kept.update(uid=uid, by=by, **k))
    confirm.passed({"task_uid": "errand:7", "widget": "run-tracker", "offered": True})
    assert kept == {"uid": "errand:7", "by": "offer", "widget": "run-tracker"}
    monkeypatch.setattr(confirm, "_slot", lambda uid: {"by": "offer", "widget": "run-tracker", "at": 1.0})
    assert confirm.started_with("errand:7") == {"widget": "run-tracker"}, "every relaunch of the row builds the same widget"
