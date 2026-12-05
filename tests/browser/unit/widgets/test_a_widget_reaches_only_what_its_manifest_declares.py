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


def test_uses_is_read_off_the_manifest_and_a_reserved_entry_is_refused():
    ok = {"uses": ["net:api.example.org", "device.location", "contacts.read", "memory.write", "connector:agenda"]}
    assert access.problem(ok) is None and access.problem({}) is None
    assert access.hosts(ok) == ["api.example.org"] and access.personal(ok) == ["contacts.read"]
    assert access.families(ok) == ["agenda"] and access.families({"connector_families": ["fotos"]}) == ["fotos"]
    assert access.personal({"uses": ["memory.read", "net:x.org"]}) == ["memory.read"]
    for bad in ("mail.read", "cluster:friends"):
        assert "reserved" in access.problem({"uses": [bad]})
    assert "not something a widget can reach" in access.problem({"uses": ["files.write"]})
    assert "list of strings" in access.problem({"uses": "contacts.read"})


def test_a_draft_says_what_it_reaches_and_names_the_hosts_it_calls(tmp_path):
    assert "no `uses`" in static._reach(_widget(tmp_path / "a", None))
    calls = "import urllib.request\n\ndef view_data(q=''):\n    return {}\n"
    assert "declares no host" in static._reach(_widget(tmp_path / "b", [], data=calls))
    assert static._reach(_widget(tmp_path / "c", ["net:api.example.org"], data=calls)) is None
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
    _widget(catalog, None)                                 # made before this door: not held to a list it never wrote
    with budget.running(WID, 5):
        outcome.call(f"{WID}:anything.example.org", "get", lambda: made.append(1))
    assert len(made) == 2


@pytest.mark.parametrize("lang, said", [("en", "your contacts"), ("es", "tus contactos")])
def test_an_install_that_would_read_his_data_asks_him_first(catalog, tmp_path, monkeypatch, lang, said):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    draft = _widget(tmp_path / "task" / "widget", ["contacts.read", "net:api.example.org"])
    install = {"verb": "install", "folder": draft}
    assert worker_policy.classify_act("widget_build", install) == worker_policy.CONFIRM
    question = worker_policy._confirm_question("widget_build", install)
    assert WID in question and said in question and "api.example.org" in question
    assert worker_policy.classify_act("widget_build", {"verb": "check", "folder": draft}) == worker_policy.ALLOW
    _widget(catalog, ["contacts.read"])                    # installed and already reading them: not asked again
    assert worker_policy.classify_act("widget_build", install) == worker_policy.ALLOW
    plain = _widget(tmp_path / "other" / "widget", ["net:api.example.org"])
    assert worker_policy.classify_act("widget_build", {"verb": "install", "folder": plain}) == worker_policy.ALLOW
