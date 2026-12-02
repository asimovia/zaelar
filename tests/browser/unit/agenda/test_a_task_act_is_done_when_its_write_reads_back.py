"""An agenda act is DONE only when its write reads back, and the model reads it (node 4.624).

Measured on the operator's engine: «añade a mis tareas de la agenda "prueba composer"» was written to the store
(its list, General) and answered «Hecho»; two turns later `show_tasks` came back to the model as the agenda's whole
VIEW — `plan`, «0 tareas planificadas» — with the act's own fields cut off by the bounded receipt, and the model told
him the task did not exist. The class: the agenda answered `{**view, **act}`, so what the act did came LAST, behind
the screen's data, and no task act said what its list holds. Pinned here, through the receipt the model reads:
  · an act's own fields come first (`data.answer`), the view never shadows them;
  · every task act reads its list back from the SAVED store (`tasklists.read_back`): `list_items` as the screen
    numbers them, and a write the store does not show — an added task missing, a removed one still there — is
    refused, never «done»;
  · `show_tasks` answers what the list holds.
Disarms seen red: the view-first merge restored; the read-back that never compares.
"""
from __future__ import annotations

import pytest

from nucleo.conversation_host.acts_widget import receipt


@pytest.fixture
def ag(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real agenda."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    return _d


def _titles(r: dict) -> list[str]:
    return [i["title"] for i in r.get("list_items") or []]


@pytest.mark.parametrize("title,other", [("prueba composer", "comprar pan"), ("call the plumber", "pay rent")])
def test_the_model_reads_the_task_it_added_and_the_list_it_shows(ag, title, other):
    ag.apply_action("add_task", {"title": other})
    added = receipt("agenda", ag.apply_action("add_task", {"title": title}), True)
    assert title in _titles(added) and other in _titles(added), added          # what the act did reaches the model
    shown = receipt("agenda", ag.apply_action("show_tasks", {}), True)
    assert {title, other} <= set(_titles(shown)), shown
    done = receipt("agenda", ag.apply_action("done", {"task": title}), True)
    assert {"title": title, "status": "done"}.items() <= next(
        i for i in done["list_items"] if i["title"] == title).items(), done


def test_a_task_with_a_day_and_an_hour_reads_them_back(ag):
    """Sandbox, real model, 2026-12-02: «add buying bread to my agenda tomorrow at six» stored the task with its day
    and hour, but the receipt's row said only its title — the model could not see the hour, changed the task again
    (a receipt that could not be verified) and told him «I couldn't confirm the time». The row reads back what was
    written; a task with no day says none."""
    added = receipt("agenda", ag.apply_action("add_task", {"title": "w_bread", "date": "2026-12-03", "time": "18:00"}), True)
    row = next(i for i in added["list_items"] if i["title"] == "w_bread")
    assert (row.get("date"), row.get("time")) == ("2026-12-03", "18:00"), row
    plain = receipt("agenda", ag.apply_action("add_task", {"title": "w_milk"}), True)
    assert not {"date", "time"} & set(next(i for i in plain["list_items"] if i["title"] == "w_milk")), plain


def test_the_view_never_shadows_the_acts_answer(ag):
    res = ag.apply_action("add_task", {"title": "regar las plantas"})
    keys = list(res)
    assert keys.index("list_items") < keys.index("plan") and res["ok"] is True
    assert "tasks" in res and "plan" in res                                    # the screen still gets its view


def test_a_write_the_store_does_not_show_is_never_done(ag, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "save", lambda wid, data: data)                # the write never lands
    res = ag.apply_action("add_task", {"title": "pagar el seguro"})
    assert res.get("ok") is False and "pagar" not in str(_titles(res)), res
    assert "did not reach" in str(res.get("error"))


def test_a_removed_task_still_in_the_store_is_never_done(ag, monkeypatch):
    ag.apply_action("add_task", {"title": "llamar al taller"})
    from widgets import store
    monkeypatch.setattr(store, "save", lambda wid, data: data)
    assert ag.apply_action("delete_task", {"task": "llamar al taller"}).get("ok") is False
