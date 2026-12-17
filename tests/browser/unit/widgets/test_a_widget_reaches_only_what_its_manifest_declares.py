"""What a widget reaches is declared in its manifest (`uses`) and given through one door (`widgets/access.py`): the
person's data only as declared rows, a host only when named, and an install that would read their data asks first."""
from __future__ import annotations

import json
import os

import pytest

from connectors import outcome
from nucleo.cli import worker_policy
from widgets import access, budget, paths, rows, runtime
from widgets.check import static

WID = "zzreach"


def _widget(root, uses, data="", js="export function render(el){}\n"):
    folder = root / WID
    folder.mkdir(parents=True, exist_ok=True)
    man = {"id": WID, "title": "Reach zz"}
    if uses is not None:
        man["uses"] = uses
    (folder / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    (folder / "widget.js").write_text(js, encoding="utf-8")
    if data:
        (folder / "data.py").write_text(data, encoding="utf-8")
    return str(folder)


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    runtime.invalidate()
    yield tmp_path / "widgets"
    paths.forget_modules(WID)
    runtime.invalidate()


def test_uses_is_read_off_the_manifest_and_what_no_shipped_widget_offers_is_refused():
    ok = {"uses": ["net:api.example.org", "device.location", "contacts.read", "memory.write", "connector:agenda"]}
    assert access.problem(ok) is None and access.problem({}) is None
    assert access.hosts(ok) == ["api.example.org"] and access.personal(ok) == ["contacts.read"]
    assert access.families(ok) == ["agenda"] and access.families({"connector_families": ["fotos"]}) == ["fotos"]
    assert access.personal({"uses": ["memory.read", "net:x.org"]}) == ["memory.read"]
    for bad in ("mail.read", "cluster:friends"):       # no shipped widget offers them: nothing to promise
        assert "not something a widget can reach" in access.problem({"uses": [bad]})
    assert "not something a widget can reach" in access.problem({"uses": ["files.write"]})
    assert "list of strings" in access.problem({"uses": "contacts.read"})


@pytest.mark.parametrize("brings", ["import urllib.request", "from urllib import request", "import http.client",
                                    "import socket", "import requests", "import subprocess", "m = __import__('socket')",
                                    "import importlib", "import os\nos.system('curl x.org')", "import os\np = os.popen",
                                    "import os\nos.execv('/usr/bin/curl', [])", "import os\nos.spawnlp(0, 'curl')",
                                    "from os import system", "from os import *"])
def test_a_draft_reaches_the_network_only_through_its_door(tmp_path, brings):
    assert "no `uses`" in static._reach(_widget(tmp_path / "a", None))
    body = "\n\ndef view_data(q=''):\n    return {}\n"
    direct = static._reach(_widget(tmp_path / "b", ["net:api.example.org"], data=brings + body))
    assert "outside its door" in direct and ".fetch(url)" in direct      # declared or not: never by itself
    door = "import os\nfrom urllib.parse import quote\nfrom widgets import access\nHERE = os.path.dirname(__file__)\n" + body
    assert static._reach(_widget(tmp_path / "c", ["net:api.example.org"], data=door)) is None


def test_fetch_reaches_a_declared_host_and_no_other_not_even_by_a_redirect(catalog, monkeypatch):
    import urllib.request
    _widget(catalog, ["net:api.example.org"])
    opened, reported = [], []

    class _Answer:
        status, headers = 200, {"Content-Type": "text/plain"}
        def read(self, n): return b"hello"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class _Opener:
        def __init__(self, handler): self.handler = handler()
        def open(self, req, timeout):
            opened.append((req.full_url, req.get_method(), timeout))
            if req.full_url.endswith("/short"):
                for path in ("step", "pin"):
                    req = self.handler.redirect_request(req, None, 302, "Found", {}, "https://api.example.org/" + path)
            if req.full_url.endswith("/moved"):
                self.handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example.org/x")
            return _Answer()

    monkeypatch.setattr(urllib.request, "build_opener", _Opener)
    call = outcome.call
    monkeypatch.setattr(outcome, "call", lambda who, verb, fn, **kw: reported.append((who, verb)) or call(who, verb, fn, **kw))
    door = access.of(WID)
    assert door.fetch("https://api.example.org/v1?q=1") == {"status": 200, "headers": {"Content-Type": "text/plain"}, "text": "hello"}
    assert reported == [(f"{WID}:api.example.org", "fetch")] and opened[0][:2] == ("https://api.example.org/v1?q=1", "GET")
    for url in ("https://www.example.net/", "file:///etc/hosts", "https://api.example.org/moved"):
        with pytest.raises(access.Refused, match="does not declare"):
            door.fetch(url)
    assert len(opened) == 2                                # the undeclared host and the file were never opened
    assert door.fetch("https://api.example.org/short")["url"] == "https://api.example.org/pin"


def test_a_draft_names_the_hosts_its_screen_loads_from(tmp_path):
    tiles = 'export function render(el){ el.innerHTML = "<img src=\\"https://tile.example.org/1.png\\">"; }\n'
    named = _widget(tmp_path / "d", ["net:api.example.org"], js=tiles)
    assert "net:tile.example.org" in access.problem(json.load(open(os.path.join(named, "manifest.json"))), named)


def test_the_persons_data_is_given_only_as_the_rows_the_manifest_declared(catalog, monkeypatch):
    _widget(catalog, ["contacts.read"])
    seen = []
    monkeypatch.setattr(rows, "declared", lambda wid: {"contacts": {}, "groups": {}} if wid == "contactos" else {})
    monkeypatch.setattr(rows, "select", lambda wid, coll, where: seen.append((wid, coll, where)) or [{"name": "Quinn"}])
    door = access.of(WID)
    assert door.rows("contacts.read", "contacts", {"name~": "qui"}) == [{"name": "Quinn"}]
    assert seen == [("contactos", "contacts", {"name~": "qui"})]
    with pytest.raises(access.Refused, match="does not declare «agenda.read»"):
        door.rows("agenda.read", "meetings")
    with pytest.raises(access.Refused, match="declares no collection"):
        door.rows("contacts.read", "passwords")
    with pytest.raises(access.Refused, match="does not declare «memory.read»"):
        door.recall("my house")
    from memory import api as memory
    asked = []
    monkeypatch.setattr(memory, "recall", lambda q, **kw: asked.append((q, kw["where"])) or {"lines": [{"text": "home: Olavide"}]})
    _widget(catalog, ["memory.read"])
    assert access.of(WID).recall("my house") == ["home: Olavide"] and asked == [("my house", "memory")]
    with budget.running(WID, 5), pytest.raises(access.Refused, match="asked for the access of"):
        access.of("agenda")                                # inside its hook, only its own door


def test_a_widget_that_declares_its_hosts_calls_no_other(catalog):
    _widget(catalog, ["net:api.example.org"])
    made = []
    with budget.running(WID, 5):
        outcome.call(f"{WID}:api.example.org", "get", lambda: made.append(1))
        with pytest.raises(budget.Over, match="does not declare"):
            outcome.call(f"{WID}:evil.example.org", "get", lambda: made.append(1))
    _widget(catalog, None)                                 # made for him with no `uses`: no network (INI-083 N8)
    with budget.running(WID, 5), pytest.raises(budget.Over, match="does not declare"):
        outcome.call(f"{WID}:anything.example.org", "get", lambda: made.append(1))
    assert len(made) == 1


@pytest.mark.parametrize("lang, said", [("en", "your contacts"), ("es", "tus contactos")])
def test_an_install_that_would_read_his_data_asks_him_first(catalog, tmp_path, monkeypatch, lang, said):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    draft = _widget(tmp_path / "task" / "widget", ["contacts.read", "net:api.example.org"])
    install = {"verb": "install", "folder": draft}
    from nucleo.cli import worker_api_widget
    row = object()
    assert worker_policy.classify_act("widget_build", install, row) == worker_policy.ALLOW, "not checked yet: the act checks first (N3)"
    monkeypatch.setattr(worker_api_widget, "checked_green", lambda rec, folder: rec is row)   # the door checked it green
    assert worker_policy.classify_act("widget_build", install, row) == worker_policy.CONFIRM
    question = worker_policy._confirm_question("widget_build", install, row)
    assert WID in question and said in question and "api.example.org" in question
    assert worker_policy.classify_act("widget_build", {"verb": "check", "folder": draft}, row) == worker_policy.ALLOW
    _widget(catalog, ["contacts.read"])                    # reading them, but his yes never named this host (N8/N19)
    assert worker_policy.classify_act("widget_build", install, row) == worker_policy.CONFIRM
    _widget(catalog, ["contacts.read", "net:api.example.org"])   # installed reading them, to that host: not asked again
    assert worker_policy.classify_act("widget_build", install, row) == worker_policy.ALLOW
    plain = _widget(tmp_path / "other" / "widget", ["net:api.example.org"])
    assert worker_policy.classify_act("widget_build", {"verb": "install", "folder": plain}, row) == worker_policy.ALLOW


def test_what_a_shipped_widget_declares_grants_only_from_its_folder(tmp_path, monkeypatch):
    """The trust anchor is the FOLDER (`paths.shipped`), never a field: a generated widget that writes `engine:`,
    `template` or `offers` into its manifest grants itself nothing, and a new shipped widget enters by declaring them
    — no list of ids in the engine to touch (INI-083 system 4)."""
    import os
    from widgets import install, paths, validator
    shipped = os.path.join(paths.BUILTIN_ROOT, "musica")
    assert "connectors" in validator._imports_allowed(paths.shipped()["musica"], shipped)
    forged = {"uses": ["engine:connectors"], "template": True, "offers": ["mail.read"]}
    assert validator._imports_allowed(forged, str(tmp_path / "widgets" / "forged")) == {"widgets"}
    src = "def view_data(q=''):\n    import connectors\n    return {}\n"
    assert "non-stdlib 'connectors'" in validator._scan_data_py(src, validator._imports_allowed(forged, str(tmp_path)))
    assert "not something a widget can reach" in access.problem({"uses": ["mail.read"]})
    monkeypatch.setattr(paths, "shipped", lambda: {"weather": {"template": True, "offers": ["forecast.read"]}})
    assert install.templates() == [os.path.join(paths.BUILTIN_ROOT, "weather")]
    assert access._reads() == {"forecast.read": "weather"} and access.problem({"uses": ["forecast.read"]}) is None
