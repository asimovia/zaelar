"""A widget made for the user runs in the widget host, not in the engine (`widgets/host.py`, INI-083 B step 1): its
python lives in another process that holds none of the engine, it reaches its store and the network only through the
doors, a hook that hangs is cut without touching the engine, and the host says its network is not closed by the
system yet.

A call cut on the way runs once more only when its READER declares it (`again`); the widget charged for a hang is the
one whose call the host said started, never one that waited behind it; the check refuses an engine import as the host
does (the Advisor's X1–X3).

Disarm: route every widget in-process (`hooks._apart` → False) and the pid tests go red (same pid); a rerun by hook
name, charging the call whose time expired, or no refusal in the check child: one red each."""
from __future__ import annotations

import asyncio
import json
import os
import socket
import threading

import pytest

from widgets import host, paths, runtime, server_api, store
from widgets.check import budgets as B

WID = "zzhosted"
_DATA = '''
import os, sys, time
from widgets import store, access

WID = "zzhosted"


def view_data(q=""):
    print("a widget that prints does not break the wire")
    if q == "slow":
        time.sleep(1)
    return {"pid": os.getpid(), "q": q, "count": len(store.load(WID, {"items": []}).get("items", [])),
            "engine": sorted(m for m in ("memory", "nucleo", "connectors", "voice") if m in sys.modules)}


def apply_action(action, payload):
    if action == "add":
        db = store.load(WID, {"items": []})
        db["items"].append(payload.get("x"))
        store.save(WID, db)
        return {"ok": True}
    if action == "hang":
        time.sleep(float(payload.get("s") or 30))
        return {"ok": True}
    if action == "other_store":
        return {"ok": True, "got": store.load("clock", {})}
    if action == "fetch":
        return access.of(WID).fetch("https://example.org/")
    if action == "socket":
        s = __import__("so" + "cket").create_connection(("127.0.0.1", int(payload["port"])), timeout=2)
        s.close()
        return {"ok": True, "reached": True}
    if action == "import_engine":
        import nucleo  # noqa: F401
        return {"ok": True}
    return {"ok": False}
'''


def _run(fn, *args, **kwargs):
    return asyncio.run(server_api._run_widget(WID, fn, *args, **kwargs))


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets" / "_data"))
    monkeypatch.setattr(host, "GRACE", 0.3)
    folder = tmp_path / "widgets" / WID
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"id": WID, "title": "Hosted zz"}), encoding="utf-8")
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    runtime.invalidate()
    paths.forget_modules(WID)
    yield folder
    paths.forget_modules(WID)
    runtime.invalidate()


def test_its_python_runs_in_another_process_that_holds_none_of_the_engine(hosted):
    got = _run("view_data", q="hola")
    assert got["pid"] != os.getpid() and got["q"] == "hola", got
    assert got["engine"] == [], got
    assert WID + ".data" not in " ".join(m for m in __import__("sys").modules if m.startswith("widgets." + WID))
    refused = _run("apply_action", "import_engine", {})
    assert refused["ok"] is False and "made again" in refused["why"], refused


def test_a_fork_that_uses_the_engine_is_refused_with_a_declared_why_that_wording_tells(hosted, monkeypatch):
    (hosted / "data.py").write_text("from memory import api\n\ndef view_data(q=''):\n    return {}\n", encoding="utf-8")
    paths.forget_modules(WID)
    refused = _run("view_data")
    assert "made again" in refused["why"], refused
    from nucleo import wording
    from nucleo.request import refusal_line
    heard = []
    monkeypatch.setattr(wording, "_ask", lambda system, user, seat: heard.append(user) or "It can't: remake it.")
    assert asyncio.run(refusal_line.said(WID, refused)) == "It can't: remake it."
    assert refused["why"] in heard[0] and "could NOT be done" in heard[0], heard


def test_its_store_is_the_engines_and_only_its_own(hosted):
    assert _run("apply_action", "add", {"x": "a"}) == {"ok": True}
    assert store.load(WID, {}) == {"items": ["a"]}                     # written by the engine's own `store.save`
    assert _run("view_data")["count"] == 1
    assert "own store" in _run("apply_action", "other_store", {})["error"]


def test_the_network_door_is_the_engines(hosted):
    assert "does not declare" in _run("apply_action", "fetch", {})["error"]


def test_a_hook_that_hangs_ends_by_its_time_and_the_host_goes_without_the_engine(hosted, monkeypatch):
    monkeypatch.setattr(B, "CALL_SECONDS", 0.3)
    before = host.health()["restarts"]
    res = _run("apply_action", "hang", {"s": 30})
    assert "ended after" in res["error"], res
    asyncio.run(asyncio.sleep(0.8))                                     # past its grace: the host is killed
    assert host.health()["restarts"] == before + 1
    assert _run("view_data")["count"] == 0                             # a new host answers the next call
    assert asyncio.run(server_api._run_widget("clock", "view_data")) is not None   # the engine's own run on


def test_the_widget_that_keeps_hanging_is_suspended_until_installed_again(hosted, monkeypatch):
    monkeypatch.setattr(B, "CALL_SECONDS", 0.2)
    for _ in range(host.FAULTS):
        _run("apply_action", "hang", {"s": 30})
        asyncio.run(asyncio.sleep(0.6))
    assert WID in host.health()["suspended"]
    assert "suspended" in _run("view_data")["error"]
    paths.forget_modules(WID)                                          # installed again
    assert WID not in host.health()["suspended"] and "pid" in _run("view_data")


def test_a_call_cut_on_the_way_runs_once_more_only_when_its_reader_declares_it(hosted, monkeypatch):
    monkeypatch.setattr(B, "CALL_SECONDS", 5)
    got: dict = {}
    act = threading.Thread(target=lambda: got.update(a=_run("apply_action", "hang", {"s": 2})))
    read = threading.Thread(target=lambda: got.update(r=_run("view_data", q="slow", again=True)))
    plain = threading.Thread(target=lambda: got.update(p=_run("view_data", q="slow")))
    act.start(), read.start(), plain.start()
    asyncio.run(asyncio.sleep(0.5))
    host._state["host"].kill()                              # the host goes with an action and two reads in course
    act.join(), read.join(), plain.join()
    assert "outcome is unknown" in got["a"]["error"], got
    assert isinstance(got["r"], dict) and got["r"].get("q") == "slow", (got, host.health())
    assert "outcome is unknown" in got["p"]["error"], got   # a reader that did not declare it: not run twice


def test_the_widget_charged_is_the_one_whose_call_started_not_the_one_waiting_behind_it(hosted, monkeypatch):
    slow = "zzslowload"
    folder = hosted.parent / slow
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"id": slow, "title": "Slow zz"}), encoding="utf-8")
    (folder / "data.py").write_text("import time\ntime.sleep(30)\n\ndef view_data(q=''):\n    return {}\n",
                                    encoding="utf-8")
    runtime.invalidate()
    from widgets import hooks
    before = {k: list(v) for k, v in host._faults.items()}
    loads = threading.Thread(target=lambda: hooks.call(slow, "view_data", wait=5))      # its load hangs, in its time
    loads.start()
    asyncio.run(asyncio.sleep(0.2))
    waits = hooks.call(WID, "view_data", wait=0.3, strict=True)   # queued behind that load: it never started
    asyncio.run(asyncio.sleep(0.8))                                # past its grace: the host goes
    loads.join()
    assert "ended after" in waits["error"], waits
    assert len(host._faults.get(slow, [])) == len(before.get(slow, [])) + 1, host._faults
    assert len(host._faults.get(WID, [])) == len(before.get(WID, [])), host._faults
    paths.forget_modules(slow)


def test_indirect_network_still_goes_out_in_step_one_and_the_health_says_so(hosted):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    try:
        assert _run("apply_action", "socket", {"port": srv.getsockname()[1]}) == {"ok": True, "reached": True}
    finally:
        srv.close()
    assert host.health()["network"].startswith("open")


def test_every_reader_through_the_door_reaches_the_host_and_never_imports_it_here(hosted):
    import sys
    from widgets import hooks
    got = hooks.call(WID, "view_data", q="door", wait=2)
    assert got["pid"] != os.getpid() and got["q"] == "door"
    assert hooks.has(WID, "apply_action") and not hooks.has(WID, "nothing_like_it") and hooks.loads(WID) == ""
    assert not [m for m in sys.modules if m.startswith(f"widgets.{WID}")]      # its python never ran in the engine


def test_a_tick_takes_its_ctx_across(hosted):
    (hosted / "data.py").write_text(_DATA + "\n\ndef tick(ctx):\n    return {'ctx': type(ctx).__name__}\n",
                                    encoding="utf-8")
    paths.forget_modules(WID)
    from widgets import background
    assert background._call_tick(WID) == {"ctx": "_Door"}


def test_an_import_by_another_road_is_told(hosted, monkeypatch):
    import importlib
    import voice.observer as observer
    told = []
    monkeypatch.setattr(observer, "emit", lambda fam, kind, **k: told.append((fam, kind, k.get("text"))))
    paths.roots()
    importlib.import_module(f"widgets.{WID}.data")
    assert ("widget", "escaped", f"widgets.{WID}") in told


def test_the_check_refuses_an_engine_import_as_the_host_does(hosted):
    from widgets.check import data as check_data
    (hosted / "data.py").write_text("from memory import api  # noqa\n\ndef view_data(q=''):\n    return {}\n",
                                    encoding="utf-8")
    got, why = check_data.measure(str(hosted), WID)
    assert not why and any("does not import the engine ('memory')" in p for p in got["problems"]), (got, why)
