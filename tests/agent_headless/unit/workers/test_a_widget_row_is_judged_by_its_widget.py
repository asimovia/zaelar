"""A row that builds a widget is a widget's row from birth to ending: what he looks at is the widget (no results
sheet, no research brief), its ending is judged by the widget's acceptance criteria alone, a new widget is named by
its first draft, and what the install door put in his catalog is read on the row whatever its ending."""
from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest

from nucleo import surfaces
from nucleo.circuit import breadth, spec
from nucleo.cli import worker_api_widget
from nucleo.conversation_host import acts_life, open_block
from nucleo.dispatch import confirm
from nucleo.request import kind as _kind
from widgets import acceptance, install, paths


def test_a_build_is_born_looking_at_its_widget_whatever_surface_the_call_named():
    ctx = {_kind.KEY: {"choice": _kind.BUILD, "confidence": 1.0}, "surface": "item"}
    born = acts_life.born_with(ctx, {"request": "a widget that keeps my expenses in a database", "widget": "my-expenses"})
    assert born["widget"] == "my-expenses" and born["surface"] == surfaces.WIDGET
    assert not surfaces.opens_sheet(born["surface"]) and surfaces.not_researched(born["surface"])
    assert surfaces.not_researched(surfaces.IMAGES) and not surfaces.not_researched(surfaces.LIST)
    other = {_kind.KEY: {"choice": "research", "confidence": 1.0}, "surface": "item"}
    assert acts_life.born_with(other, {"request": "compare databases"}) == other


def test_neither_the_breadth_judge_nor_an_empty_sheet_speaks_for_a_widget_row(monkeypatch):
    brief = {"goal": "pick a database", "breadth": {"min_candidates": 12}, "deliverable": {"n_final": 5}}
    monkeypatch.setattr(breadth, "brief_of", lambda rec: brief)
    monkeypatch.setattr(breadth, "progress", lambda sheet, considered=-1: {"explored": 0, "rows": 0, "sources": []})
    asked = []

    async def _never(msgs, timeout):
        asked.append(msgs)
        return '{"enough": false, "why": "nothing was explored"}'
    monkeypatch.setattr(breadth, "_ask", _never)
    end = acceptance.done_when("my-expenses")
    row = lambda dw: SimpleNamespace(status="done", handoff="", sheet="r-5", considered=-1, ok=True, kept=0,
                                     surface=surfaces.VOICE, done_when=dw, task_id="5", uid="r-5", breadth="unset")
    # judged by its end state alone because that end DECLARES a receipt on the row — read off the row, any surface
    built, searched = row(end), row({k: v for k, v in end.items() if k != spec.RECEIPT})
    assert asyncio.run(breadth.judge(built)) is None and built.breadth is None and asked == []
    assert breadth.another_round(built) == "" and breadth.delivered_nothing(built) == ""
    assert asyncio.run(breadth.judge(searched))["enough"] is False and breadth.another_round(searched)
    assert breadth.delivered_nothing(searched) == breadth.NOTHING_DELIVERED


@pytest.fixture
def row(tmp_path, monkeypatch):
    """A build's row born with a handle cut from his words, its slot and its spec kept in memory."""
    slot = {confirm.WIDGET: "keep-my-expenses", "by": "order"}
    kept = {"done_when": acceptance.done_when("keep-my-expenses"), "replaceable": False, "task_id": "r-5"}
    monkeypatch.setattr(confirm, "started_with", lambda uid: dict(slot) if uid == "r-5" else {})
    monkeypatch.setattr(confirm, "confirmed_on_row", lambda uid, by="yes", **k: slot.update(k))
    monkeypatch.setattr(confirm, "building", lambda wid: "r-9" if wid == "being-built" else "")
    monkeypatch.setattr(spec, "open_specs", lambda now=None: [kept])
    monkeypatch.setattr(spec, "persist", lambda uid, e: None)
    monkeypatch.setattr(worker_api_widget, "drafts_of", lambda rec: str(tmp_path / "widget"))
    monkeypatch.setattr(paths, "dir_for", lambda wid: "/shipped/clock" if wid == "clock" else None)
    monkeypatch.setattr(install, "draft", lambda wid, into: (os.makedirs(os.path.join(into, wid), exist_ok=True),
                                                             {"ok": True, "widget": wid})[1])
    rec = SimpleNamespace(uid="r-5", task_id="5", done_when=dict(kept["done_when"]))
    return SimpleNamespace(rec=rec, slot=slot, spec=kept,
                           draft=lambda wid: asyncio.run(worker_api_widget.run(rec, {"verb": "draft", "id": wid})))


def test_a_new_widget_is_named_by_its_first_draft_and_its_end_state_follows_the_name(row):
    for taken in ("clock", "being-built"):                 # one he has, one another row builds: never this row's name
        assert row.draft(taken)["ok"] is False and row.slot[confirm.WIDGET] == "keep-my-expenses"
    assert row.draft("My Expenses")["result"]["widget"] == "my-expenses"
    end = acceptance.done_when("my-expenses")
    assert row.slot[confirm.WIDGET] == "my-expenses" and row.slot["by"] == "order"
    assert row.rec.done_when == end and row.spec["done_when"] == end and row.spec["target"] == "my-expenses:acceptance"


def test_a_row_born_with_no_id_is_named_and_bound_by_its_first_draft(row):
    row.slot[confirm.WIDGET] = ""                       # the call named no widget: nothing cut from his words
    assert row.draft("clock")["ok"] is False              # one he has is never a new one's name
    assert row.draft("Gastos de casa")["result"]["widget"] == "gastos-de-casa"
    end = acceptance.done_when("gastos-de-casa")
    assert row.slot[confirm.WIDGET] == "gastos-de-casa" and row.rec.done_when == end and row.spec["done_when"] == end


@pytest.mark.parametrize("name, wid", [("Navegación del niño", "navegacion-del-nino"),      # es
                                       ("Météo à Genève", "meteo-a-geneve"),                 # fr
                                       ("Straße und Öffnungszeiten", "strasse-und-offnungszeiten"),   # de
                                       ("天气预报", "widget-r-5"), ("Погода", "widget-r-5"), ("الطقس", "widget-r-5"),
                                       ("Café 東京", "widget-r-5")])   # never a cut of a mixed name
def test_a_new_widgets_id_comes_whole_out_of_a_name_in_any_script(row, name, wid):
    """A Latin name is transliterated, never cut at its accents; a name in another script takes its row's id."""
    row.slot[confirm.WIDGET] = ""
    assert row.draft(name)["result"]["widget"] == wid and row.slot[confirm.WIDGET] == wid
    assert row.rec.done_when == acceptance.done_when(wid)


def test_once_its_draft_is_taken_the_row_builds_that_widget_and_no_other(row):
    assert row.draft("keep-my-expenses")["ok"] is True          # the handle it was born with also stands
    refused = row.draft("my-expenses")
    assert refused["ok"] is False and "keep-my-expenses" in refused["error"]
    assert row.slot[confirm.WIDGET] == "keep-my-expenses" and row.rec.done_when == acceptance.done_when("keep-my-expenses")


def test_what_the_install_door_installed_is_read_on_the_row_whatever_its_ending(monkeypatch):
    receipts: dict = {}
    store = SimpleNamespace(artifact_put=lambda uid, slot, payload: receipts.update({(uid, slot): payload}),
                            artifact_get=lambda uid, slot: receipts.get((uid, slot)))
    monkeypatch.setattr("nucleo.circuit.ledger.store", lambda: store)
    monkeypatch.setattr(worker_api_widget, "_draft_folder", lambda rec, raw: (str(raw), ""))
    monkeypatch.setattr(acceptance, "unfit", lambda folder, answered: "")         # its requirements fit (N6)
    monkeypatch.setattr(worker_api_widget, "_kept_check", lambda rec, folder: {"folder": folder, "revision": "0e1f",
                                                                               "report": {"ok": True, "levels": []}, "copied": ""})   # checked green
    monkeypatch.setattr(install, "install", lambda folder, *a: {"ok": True, "widget": "my-expenses", "revision": "0e1f"})
    monkeypatch.setattr("nucleo.workers.reports.session_progress", lambda *a, **k: None)
    rec = SimpleNamespace(uid="r-5", task_id="5")
    assert asyncio.run(worker_api_widget.run(rec, {"verb": "install", "folder": "/row/widget/my-expenses"}))["ok"] is True
    assert worker_api_widget.installed_by("r-5")["widget"] == "my-expenses" and worker_api_widget.installed_by("r-4") == {}
    failed = {"id": "r-5", "num": 5, "owner": "worker", "state": "failed", "title": "Expenses widget", "outcome": "x"}
    for said in (open_block.did(failed), open_block.line({**failed, "state": "running"}, 0.0)):
        assert "INSTALLED" in said and "«my-expenses»" in said
    assert "INSTALLED" not in open_block.did({**failed, "id": "r-4"})


@pytest.mark.parametrize("lang", ["en", "es"])
def test_a_new_widgets_worker_is_told_to_name_it_and_one_of_his_keeps_its_id(monkeypatch, lang):
    from nucleo.workers.prompts import build, playbook
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    monkeypatch.setattr(paths, "dir_for", lambda wid: "/shipped/clock" if wid == "clock" else None)
    said = lambda wid: build._build_prompt("r", "", True, playbook=playbook.WIDGET, task_context={"widget": wid})
    new, unnamed, his = said("keep-my-expenses"), said(""), said("clock")
    assert "draft <id>" in new and "draft keep-my-expenses" not in new and "draft <id>" in unnamed
    assert "draft clock" in his


def test_a_change_the_door_refused_is_not_done_however_met_the_widget_he_had_is(monkeypatch):
    """A change of a widget he has: its installed criteria are all met before the row starts. The row is done only
    once the install door put a cut of that widget in the catalog FOR THIS ROW, after the row began."""
    from nucleo import circuit
    from nucleo.circuit import continuation, verify
    receipts: dict = {}
    store = SimpleNamespace(artifact_put=lambda uid, slot, payload: receipts.update({(uid, slot): payload}),
                            artifact_get=lambda uid, slot: receipts.get((uid, slot)))
    monkeypatch.setattr("nucleo.circuit.ledger.store", lambda: store)
    monkeypatch.setattr(confirm, "started_with", lambda uid: {confirm.WIDGET: "expenses"} if uid == "r-6" else {})
    monkeypatch.setattr(spec, "of_task", lambda uid: {"born": 1000.0, "met_at_birth": True, "replaceable": False})
    monkeypatch.setattr(spec, "bind_sheet", lambda dw, sheet: dw)
    monkeypatch.setattr(verify, "check", lambda dw, now=None: True)            # the widget he had: every criterion met
    monkeypatch.setattr(continuation, "met_at_birth", lambda rec: True)
    monkeypatch.setattr(worker_api_widget, "_draft_folder", lambda rec, raw: (str(raw), ""))
    monkeypatch.setattr(acceptance, "unfit", lambda folder, answered: "")         # its requirements fit (N6)
    monkeypatch.setattr(worker_api_widget, "_kept_check", lambda rec, folder: {"folder": folder, "revision": "0e1f",
                                                                               "report": {"ok": True, "levels": []}, "copied": ""})   # checked green
    monkeypatch.setattr("nucleo.workers.reports.session_progress", lambda *a, **k: None)
    rec = SimpleNamespace(uid="r-6", task_id="6", sheet="", done_when=acceptance.done_when("expenses"))
    install_it = lambda: asyncio.run(worker_api_widget.run(rec, {"verb": "install", "folder": "/row/widget/expenses"}))
    not_installed = spec.receipt_owed("r-6", rec.done_when)
    assert not_installed and circuit.verdict_of(rec) == ("unmet", not_installed)
    monkeypatch.setattr(install, "install", lambda folder, *a: {"ok": False, "error": "FAIL — 4 accept", "report": []})
    assert install_it()["ok"] is False and circuit.verdict_of(rec) == ("unmet", not_installed)      # the door refused
    receipts[("r-6", worker_api_widget.RECEIPT_SLOT)] = {"widget": "expenses", "revision": "old", "at": 900.0}
    assert circuit.verdict_of(rec)[0] == "unmet"                                # a receipt from before the row began
    monkeypatch.setattr(install, "install", lambda folder, *a: {"ok": True, "widget": "expenses", "revision": "0e1f"})
    assert install_it()["ok"] is True and circuit.verdict_of(rec) == ("met", "")
    no_receipt = {k: v for k, v in acceptance.done_when("expenses").items() if k != spec.RECEIPT}
    other = SimpleNamespace(uid="r-7", task_id="7", sheet="", done_when=no_receipt)
    assert circuit.verdict_of(other) == ("unverifiable", "")                    # no receipt declared: read as before
    booked = SimpleNamespace(uid="r-8", task_id="8", sheet="", done_when={**no_receipt, spec.RECEIPT: "booked"})
    assert circuit.verdict_of(booked)[0] == "unmet"                             # ANY task whose end declares a receipt
    receipts[("r-8", "booked")] = {"at": 2000.0}
    assert circuit.verdict_of(booked) == ("met", "")


def test_a_request_that_names_two_of_his_widgets_alike_changes_neither_until_the_call_names_one(monkeypatch):
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_tasks
    from widgets import read as widget_read, runtime
    tie = {"match": None, "ambiguous": True, "by_context": False,
           "candidates": [{"id": "expenses-home"}, {"id": "expenses-work"}]}
    started = []
    monkeypatch.setattr(runtime, "identify", lambda request, *a, **k: tie)
    monkeypatch.setattr(widget_read, "resolve", lambda named: named if named == "expenses-work" else None)
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda request, context=None: started.append(context) or "t1")
    call = {"request": "change the chart of my expenses widget to bars", "kind": _kind.CHANGE}
    got = acts_tasks.run("start", call)
    assert got.status == "failed" and got.data == {"reason": "name_the_widget", "field": "widget",
                                                   "candidates": ["expenses-home", "expenses-work"]}
    assert started == [] and acts_life.name_it({**call, "kind": "research"}) is None      # not widget work: no tie to break
    assert acts_life.name_it({**call, "widget": "expenses-work"}) is None                 # the call names one: it goes on
    assert acts_life._widget_of({**call, "widget": "expenses-work"}) == ("expenses-work", "expenses-work")
