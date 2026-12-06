"""INI-083, copied seed: a widget shows his data by READING it, never as a copy in its files. Pass 1 of the navigation
fire test installed a widget whose seed held his places, copied from what the build read of his memory.

Three pieces hold it. Inside the check his declared reads answer sentinel rows (`widgets/check/sentinel.py`), and a
widget that declares a read must show them; the install door refuses a draft that carries, as a whole word, a value a
widget build was handed of his records (`nucleo/workers/handed.py`); and a build that read his data installing a
widget that declares no read of it is told so.

Varied: ES and EN names; a read of his contacts and of his memory; a copy in `data.py` and in a seed file; the build's
own widget left out; a widget that is not his data's holder records nothing; a value inside a longer word; a cut
record; a session whose playbook does not keep what it was handed; a build cancelled, failed or done (its values go).
"""
from __future__ import annotations

import json
import os
import types

import pytest

from nucleo.cli import worker_api_widget
from nucleo.workers import handed
from widgets.check import data, sentinel

NAMES = {"es": ("Nora Ruiz", "Nora vive en la calle Feria 3"), "en": ("Ivy Chen", "Ivy lives at 12 Elm Street")}

_READS = '''
from widgets import access


def view_data(q=""):
    rows = access.of("zzseed").rows("contacts.read", "contacts")
    return {"names": [r.get("name") for r in rows]}
'''
_COPY = '''
def view_data(q=""):
    return {"names": [%r]}
'''


def _widget(root, py: str, uses: list[str], seed: dict | None = None) -> str:
    folder = os.path.join(str(root), "zzseed")
    os.makedirs(folder, exist_ok=True)
    man = {"id": "zzseed", "title": "Seed zz", "keywords": ["seed zz"], "screens": "shared", "uses": uses}
    files = {"manifest.json": json.dumps(man), "data.py": py, "__init__.py": "",
             "widget.js": "export function render(el, d){ el.textContent = JSON.stringify(d); }\n"}
    if seed is not None:
        files["seed.json"] = json.dumps(seed)                 # escaped: «ñ» as \\u00f1, still his value
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return folder


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_widget_that_declares_his_contacts_shows_what_it_read_and_a_copy_fails(tmp_path, lang, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    reads = data.run(_widget(tmp_path / "a", _READS, ["contacts.read"]), "zzseed", {})
    assert not reads.get("problems"), reads
    assert sentinel.reached(reads["evidence"]["returned"])
    copy = data.run(_widget(tmp_path / "b", _COPY % NAMES[lang][0], ["contacts.read"]), "zzseed", {})
    assert any(sentinel.MARK in p and "contacts.read" in p for p in copy["problems"]), copy


@pytest.fixture
def row(monkeypatch):
    """A widget build's row: its playbook keeps what it was handed (`playbook.KEEPS_HANDED`)."""
    kept: dict = {}
    rows = {"u1": {"playbook": "widget"}, "u2": {"playbook": "errand"}}
    store = types.SimpleNamespace(artifact_get=lambda uid, slot: kept.get((uid, slot)),
                                  artifact_put=lambda uid, slot, v: kept.update({(uid, slot): json.loads(json.dumps(v))}),
                                  task_get=lambda uid: rows.get(uid),
                                  task_patch=lambda uid, **cols: rows[uid].update(cols))
    monkeypatch.setattr("nucleo.circuit.ledger.store", lambda: store)
    return types.SimpleNamespace(uid="u1", task_id="t1")


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_value_of_his_memory_in_a_seed_is_refused_at_the_door(tmp_path, row, lang):
    name, line = NAMES[lang]
    handed.note_memory(row, [{"id": 7, "text": line, "entity": name, "kind": "fact"}])
    assert handed.of("u1")["by"] == {"memory": [line, name]}
    folder = _widget(tmp_path, _READS, ["memory.read"], seed={"places": [{"who": name}]})
    said, _ = worker_api_widget._his_data(row, folder)
    assert "seed.json" in said and "memory" in said and name not in said, "the file, never the value: it is logged"
    assert worker_api_widget._his_data(row, _widget(tmp_path / "clean", _READS, ["memory.read"])) == ("", [])


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_contact_read_from_his_widget_copied_into_data_py_is_refused(tmp_path, row, lang):
    name = NAMES[lang][0]
    handed.note_widget(row, "zzseed", {"names": [{"name": "Builds own"}]})            # not a holder of his data
    handed.note_widget(row, "contactos", {"contacts": [{"name": name, "status": "active"}]})
    assert handed.of("u1")["by"] == {"contactos": [name]}, "his record's label, never its vocabulary"
    said, _ = worker_api_widget._his_data(row, _widget(tmp_path, _COPY % name, ["contacts.read"]))
    assert "data.py" in said and "contactos" in said


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_value_is_matched_as_a_whole_word_only(tmp_path, row, lang):
    name = NAMES[lang][0].split()[0]                                                     # «Nora», «Ivy»
    handed.note_widget(row, "contactos", {"contacts": [{"name": name}]})
    inside = _widget(tmp_path, _COPY % f"{name}x {name.lower()}tail", ["contacts.read"])
    assert worker_api_widget._his_data(row, inside)[0] == ""


def test_a_build_that_read_his_data_and_declares_no_read_is_told_so_not_refused(tmp_path, row):
    handed.note_memory(row, [{"text": NAMES["en"][1], "entity": NAMES["en"][0]}])
    said, notices = worker_api_widget._his_data(row, _widget(tmp_path, "def view_data(q=''):\n    return {}\n", []))
    assert said == "" and any("declares no read of his data" in n for n in notices)


def test_a_cut_record_is_said(tmp_path, row, monkeypatch):
    monkeypatch.setattr(handed, "CAP", 1)
    handed.note_memory(row, [{"text": "first fact here"}, {"text": "second fact here"}])
    _, notices = worker_api_widget._his_data(row, _widget(tmp_path, _READS, ["memory.read"]))
    assert any("not compared" in n for n in notices)


def test_only_a_playbook_that_declares_it_keeps_what_it_was_handed(row):
    from nucleo.circuit import ledger
    handed.note_memory(types.SimpleNamespace(uid="u2"), [{"text": NAMES["es"][1]}])     # an errand: nothing kept
    assert handed.of("u2") == {} and handed.SLOT in ledger._SESSION_SLOTS                # and cleared at close


@pytest.mark.parametrize("state", ["cancelled", "failed", "done"])
def test_his_values_go_when_the_build_ends_however_it_ends(row, state, monkeypatch):
    """He cancels it, the watchdog settles it, or it closes: every ending goes through `circuit.settle`."""
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    handed.note_memory(row, [{"text": NAMES["es"][1], "entity": NAMES["es"][0]}])
    assert handed.of("u1")["by"]
    from nucleo import circuit
    circuit.settle(row="u1", state=state, outcome="", by="owner")
    assert not handed.of("u1").get("by"), "his values stay on an ended row"


def test_the_widget_being_built_is_not_his_data(tmp_path, row, monkeypatch):
    monkeypatch.setattr("widgets.access.holders", lambda: {"zzseed"})
    handed.note_widget(row, "zzseed", {"rows": [{"name": "Shelf one"}]})
    folder = _widget(tmp_path, _COPY % "Shelf one", [])
    assert worker_api_widget._his_data(row, folder) == ("", [])
