"""The deliverable sheet declares what an end state reads (V2-852 T10 follow-up, 2026-11-06).

Measured on the use-case battery of 2026-11-06, in both languages and on five search errands: every worker wrote its
checkpoint-1 goal in the grammar the door asks for — `results.items[title~=…] count≥n` — and the door refused it six
times in a row as an «undeclared collection». The results sheet, the card EVERY search errand delivers into, declared
no collection at all, so no end state could ever be written against it; `hbwidget rows results list` died the same
way (`unknown_collection`), and nothing told the worker what the card reads. The class: the deliverable card declares
no collection the grammar can read, and a sheet INSTANCE is not resolved to its card.

Now: the sheet declares `items` (read from its view, listed only); an instance id (`results::<sheet>`) declares what
its card declares and its rows are read on THAT sheet, never the base card; the refusal names what the card declares;
the worker's `read` sees the declared fields even on an empty sheet. The variants are a Spanish hunt by title, an
English one by price, and the other cards still reading as before.
"""
from __future__ import annotations

import os

import pytest

from memory import db as memdb
from nucleo.circuit import spec, verify
from widgets import rows

SHEET = "ab12cd-ls1"
_ES = {"all": [{"widget": "results", "collection": "items", "where": {"title~": "sofá"}, "count": {"min": 3}}]}
_EN = {"all": [{"widget": "results", "collection": "items", "where": {"price<=": 150}, "count": {"min": 2}}]}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db()
    memdb.get_db()
    spec.reset()
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "w"))
    from widgets.results.sheet_names import sheet_key
    items = [{"title": "Sofá chaise longue gris", "price": "120 €", "url": "https://x.example/1"},
             {"title": "Sofá cama 3 plazas", "price": "140 €", "url": "https://x.example/2"},
             {"title": "Sofá de piel marrón", "price": "390 €", "url": "https://x.example/3"}]
    store.save(sheet_key(SHEET), {"title": "Sofás", "subtitle": "", "items": items})
    monkeypatch.setattr(spec, "_emit", lambda label, e, **extra: None)
    yield
    spec.reset()
    memdb.reset_db()


def _worker(uid: str, sheet: str = SHEET):
    from nucleo.workers.session import SessionRecord
    r = SessionRecord(task_id=uid[-1], goal="find me a second-hand sofa under 150", uid=uid)
    r.sheet = sheet
    return r


def test_the_sheet_declares_its_rows_and_so_does_each_of_its_instances():
    assert "items" in rows.declared("results"), "the deliverable sheet declares no collection an end state can read"
    assert rows.declared(f"results::{SHEET}") == rows.declared("results"), "an instance does not declare its card's"
    assert rows.ops_for("results", "items") == ("list",), "the sheet's rows are written by its own actions, never put/patch"
    assert "meetings" in rows.declared("agenda") and "sections" in rows.declared("documento")


@pytest.mark.parametrize("dw", [_ES, _EN], ids=["es-title", "en-price"])
def test_a_search_workers_goal_on_its_sheet_is_taken_and_bound_to_that_sheet(world, monkeypatch, dw):
    from nucleo import dispatch
    rec = _worker(uid="u-861")
    monkeypatch.setitem(dispatch._SESSIONS, "1", rec)
    why = spec.session_goal("1", dw)
    assert why == "", f"the grammar goal every search worker writes was refused: {why}"
    assert rec.done_when["all"][0]["widget"] == f"results::{SHEET}", "the goal was not bound to the errand's own sheet"
    assert (spec.of_task("u-861") or {}).get("source") == "worker"


def test_the_end_state_is_read_on_the_errands_own_sheet_never_the_base_card(world):
    own = {"all": [{"widget": f"results::{SHEET}", "collection": "items", "where": {"title~": "sofá"}, "count": {"min": 3}}]}
    assert verify.check(own) is True, "the rows on the errand's sheet were not read"
    base = {"all": [{"widget": "results", "collection": "items", "where": {"title~": "sofá"}, "count": {"min": 3}}]}
    assert verify.check(base) is False, "the bare app read as the sheet (or as unreadable)"
    cheaper = {"all": [{"widget": f"results::{SHEET}", "collection": "items", "where": {"price<=": 150}, "count": 2}]}
    assert verify.check(cheaper) is True
    assert verify.check({"all": [{"widget": f"results::{SHEET}", "collection": "items", "where": {"title~": "mesa"}}]}) is False


def test_the_refusal_names_what_the_card_declares(world, monkeypatch):
    from nucleo import dispatch
    rec = _worker(uid="u-862")
    monkeypatch.setitem(dispatch._SESSIONS, "2", rec)
    why = spec.session_goal("2", {"all": [{"widget": "results", "collection": "fichas", "where": {"title~": "x"}, "count": 3}]})
    assert why and "«results» declares: items" in why and "title" in why, why
    why = spec.session_goal("2", {"all": [{"widget": "nosuchcard", "collection": "x", "where": {"title~": "x"}}]})
    assert "«nosuchcard» is not a widget" in why, why
    # prose names no card: the worker is told what ITS sheet declares (the hotel worker of 2026-11-06 wrote
    # {"task": …, "done_when": "The top options are on his results sheet…"} and got only the shape back)
    why = spec.session_goal("2", {"task": "find hotels", "done_when": "the top options are on his results sheet"})
    assert "your sheet «results» declares: items" in why, why
    assert not rec.done_when


def test_the_generic_rows_door_and_the_workers_read_see_the_sheet(world):
    got = rows.plan(f"results::{SHEET}", "list", {"collection": "items", "where": {"title~": "sofá"}})
    assert got.get("ok") and got.get("n") == 3, got
    assert rows.plan(f"results::{SHEET}", "delete", {"collection": "items"}).get("ok") is False
    empty = rows.schema("results::never-written")
    assert "items" in empty and {"title", "url", "price"} <= set(empty["items"]["fields"]) and empty["items"]["count"] == 0
    assert rows.schema(f"results::{SHEET}")["items"]["count"] == 3


def test_every_command_the_goal_help_and_the_widget_usage_name_is_one_the_worker_can_run():
    """Measured 2026-11-06 (8 judge inputs, 18 attempts): the goal help said «`hbwidget read <widget>`», the worker
    composed `python -m nucleo.cli.hbwidget read results`, and the harness's permission gate asked for approval every
    time — a headless worker has nobody to say yes, so it could neither read the sheet's grammar nor state its end
    state. A help text names a command by the module that answers to it, and every module it names exists."""
    import importlib.util
    import re

    from nucleo.cli import report, widget
    texts = [report._GOAL_HELP, widget.__doc__ or ""]
    src = open(widget.__file__, encoding="utf-8").read()
    texts += re.findall(r'"(uso: [^"]+)"', src)
    joined = "\n".join(texts)
    assert not re.search(r"`hb[a-z]+\b", joined), "the help names a command by an alias no module answers to"
    named = set(re.findall(r"-m (nucleo\.cli\.[a-z_]+)", joined))
    assert {"nucleo.cli.widget"} <= named, named
    missing = [m for m in named if importlib.util.find_spec(m) is None]
    assert not missing, f"the help names modules that do not exist: {missing}"


@pytest.mark.parametrize("wid,key", [("map", "navigation"), ("generated", "stage")])
def test_the_goal_reads_declared_surface_fields_apart_from_the_view(world, monkeypatch, wid, key):
    from nucleo import dispatch, truth
    from nucleo.circuit import spec_declares
    from nucleo.cli import worker_api_exec
    from nucleo.conversation_host import memory_read
    from widgets import runtime, state_decl, state_render

    card = runtime.get(wid) if wid == "map" else {"id": wid, "state": {"report": {key: "text:40"}}}
    assert state_decl.problem(card) is None
    monkeypatch.setattr(runtime, "catalog", lambda: [card])
    monkeypatch.setattr(runtime, "get", lambda name: card if name == wid else None)
    monkeypatch.setattr(state_decl, "_CACHE", {})
    monkeypatch.setattr(truth, "widget_view", lambda w: {key: "ready", "private_key": "private_value"})
    monkeypatch.setattr(memory_read, "widget_facts", lambda *a, **k: dict(holds="", fields="", actions=[]))
    observed = {}
    monkeypatch.setattr(state_render, "read", lambda *a: {"surfaces": [{"fields": observed}]})
    rec = _worker(uid="u-863", sheet="")
    monkeypatch.setitem(dispatch._SESSIONS, "3", rec)
    dw = {"widget": wid, "field": f"report.{key}", "is": "ready"}
    assert spec.session_goal("3", dw) == ""
    assert verify.check(rec.done_when) is None, "the stored order is no evidence about the surface"
    observed[key] = "idle"
    assert verify.check(rec.done_when) is False
    observed[key] = "ready"
    assert verify.check(rec.done_when) is True
    assert spec._sanitize({**dw, "field": "report.private_key"}) is None
    assert "report." in spec_declares.SHAPE
    offered = worker_api_exec._what_it_offers(wid, card, full=False)
    prompt = spec._infer_messages("w")[0]["content"]
    for text in (str(offered), prompt):
        assert dw["field"] in text
        assert "private_key" not in text and "private_value" not in text
    if wid == "generated":
        assert dw["field"] in spec_declares.said_of(wid)


def test_a_generated_collection_still_reads_its_rows(world, monkeypatch):
    from nucleo import truth
    from widgets import runtime
    card = {"id": "generated", "state": {"report": {"page": "id"}}, "collections": {"entries": {"from": "view", "fields": ["title"]}}}
    monkeypatch.setattr(runtime, "get", lambda name: card if name == "generated" else None)
    monkeypatch.setattr(truth, "widget_view", lambda w: {"entries": [{"title": "w"}]})
    goal = spec._sanitize({"widget": "generated", "collection": "entries", "where": {"title": "w"}})
    assert verify.check(goal) is True


@pytest.mark.parametrize("value", [True, "false"])
def test_a_boolean_report_needs_a_specific_goal(world, monkeypatch, value):
    from nucleo.circuit import spec_declares
    from widgets import state_decl, state_render

    monkeypatch.setattr(state_decl, "_CACHE", {})
    observed = {"playing_id": "video1"}
    monkeypatch.setattr(state_render, "read", lambda *a: {"surfaces": [{"fields": observed}]})
    flag = {"widget": "youtube", "field": "report.playing", "is": value}
    which = {"widget": "youtube", "field": "report.playing_id", "is": "video1"}
    assert spec._sanitize(flag) is None
    assert spec._sanitize({"any": [flag, which]}) is None
    goal = spec._sanitize({"all": [flag, which]})
    assert goal and verify.check(goal) is None
    observed["playing"] = value is not True
    assert verify.check(goal) is False
    observed["playing"] = value is True
    assert verify.check(goal) is True
    observed["playing_id"] = "previous"
    assert verify.check(goal) is False
    assert which["field"] in spec_declares.said_of("youtube") and rows.declared("youtube")


@pytest.mark.parametrize("key", ["has_results", "available", "empty"])
def test_an_old_flag_cannot_prove_a_new_search(world, monkeypatch, key):
    from nucleo.circuit import spec_declares
    from widgets import runtime, state_decl, state_render

    card = {"id": "generated", "state": {"order": {"q": "query"},
            "report": {key: {"type": "bool", "follows": "q"}}}}
    assert state_decl.problem(card) is None
    monkeypatch.setattr(state_decl, "_CACHE", {})
    monkeypatch.setattr(runtime, "get", lambda _: card)
    monkeypatch.setattr(state_render, "read", lambda *a: {"surfaces": [{"fields": {key: True}}]})
    flag = {"widget": "generated", "field": "report." + key}
    assert verify.check({**flag, "is": True}) is True
    for condition in ({"is": True}, {"has": "tru"}, {"expect": "present"}):
        assert spec._sanitize({**flag, **condition}) is None
    assert flag["field"] not in spec_declares.report_paths(card)
    assert flag["field"] not in spec_declares.said_of("generated")


@pytest.mark.skipif(os.getenv("ZAELAR_CRITERIA_PROBE_LIVE") != "1", reason="opt-in live goal inference")
@pytest.mark.parametrize("request_text,target", [
    ("Start navigation on the map and leave it ready.", "report.navigation"),
    ("Set the stage of the generated tracker to ready.", "report.stage"),
    ("Add an entry titled Eclipse to the notebook.", "entries"),
])
def test_live_first_criterion(world, monkeypatch, request_text, target):
    """One inference on isolated declarations. No worker, connector, or private screen data."""
    import asyncio
    from unittest.mock import patch
    from nucleo import truth
    from nucleo.request import title
    from tests.conversation.benchmarks import stop_probe
    from widgets import runtime, state_decl, state_render

    cards = {"map": runtime.get("map"), "tracker": {"id": "tracker", "state": {"report": {"stage": "text:40"}}},
             "notebook": {"id": "notebook", "state": {"report": {"page": "id"}},
                          "collections": {"entries": {"from": "view", "fields": ["title"]}}}}
    assert all(state_decl.problem(card) is None for card in cards.values())
    monkeypatch.setattr(state_decl, "_CACHE", {})
    monkeypatch.setattr(runtime, "catalog", lambda: list(cards.values()))
    monkeypatch.setattr(runtime, "get", cards.get)
    monkeypatch.setattr(spec, "_assistant_names", lambda: set())
    with patch.dict(os.environ):
        stop_probe.lend_keys()
        monkeypatch.setattr(title, "spec_for_naming", stop_probe.seat)
        goal = asyncio.run(spec.infer(request_text))
    assert goal and any(c.get("field") == target or c.get("collection") == target for c in goal["all"]), goal
    observed = {}
    monkeypatch.setattr(truth, "widget_view", lambda w: observed.get(w, {}))
    monkeypatch.setattr(state_render, "read", lambda w, *a: {"surfaces": [{"fields": observed.get(w, {})}]})
    assert verify.check(goal) is not True
    observed.update(map={"navigation": "ready"}, tracker={"stage": "ready"}, notebook={"entries": [{"title": "Eclipse"}]})
    assert verify.check(goal) is True, goal


@pytest.mark.parametrize("presence", [
    {"canvas": "generated"}, {"canvas": "generated", "expect": None}, {"canvas": "generated", "expect": " VISIBLE "},
    {"desktop": "wallpaper"}, {"widget": "generated", "field": "title", "expect": ""},
    {"widget": "generated", "field": "title", "expect": " PRESENT ", "count": 5},
    {"widget": "generated", "collection": "entries", "count": {}},
    {"widget": "generated", "collection": "entries", "count": {"min": 0}},
    {"widget": "generated", "collection": "entries", "count": {"min": "-1"}},
    {"widget": "generated", "collection": "entries", "where": "ignored", "with": {"title": " "}},
    {"widget": "generated", "collection": "entries", "where": {}, "with": {}, "expect": None},
])
def test_default_presence_cannot_turn_an_old_flag_into_a_new_goal(world, monkeypatch, presence):
    from nucleo import truth
    from widgets import runtime, state_decl, state_render

    card = {"id": "generated", "state": {"report": {"has_results": "bool"}},
            "collections": {"entries": {"from": "view", "fields": ["title"]}}}
    monkeypatch.setattr(runtime, "get", lambda _: card)
    monkeypatch.setattr(state_decl, "_CACHE", {})
    monkeypatch.setattr(state_render, "read", lambda *a: {"surfaces": [{"fields": {"has_results": True}}]})
    monkeypatch.setattr(truth, "canvas_state", lambda w: "visible")
    monkeypatch.setattr(truth, "desktop_wallpaper", lambda: "old")
    monkeypatch.setattr(truth, "widget_field", lambda *a: "old")
    monkeypatch.setattr(truth, "widget_view", lambda w: {"title": "old", "entries": [{"title": "old"}]})
    flag = {"widget": "generated", "field": "report.has_results", "is": True}
    goal = {"all": [flag, presence]}
    assert verify.check(goal) is True
    assert spec._sanitize(goal) is None
    goal["all"].append({"widget": "generated", "collection": "entries", "where": {"title": "new"}})
    assert spec._sanitize(goal) and verify.check(goal) is False
