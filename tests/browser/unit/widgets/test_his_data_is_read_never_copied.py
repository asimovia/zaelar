"""INI-083: a widget shows his data by READING it, never as a copy in its files. Pass 1 of the navigation fire test
installed a widget whose seed held his places; pass 2 (N1) installed one with his three addresses in `data.py` from a
generic errand row, because the copy check only knew what a widget-playbook row had been handed.

Two pieces hold it now. Inside the check his declared reads answer sentinel rows (`widgets/check/sentinel.py`), with
every field his holders declare as his; and the install door itself (`widgets/install.copied`, run by `install.install`
on every path) refuses a draft that carries, as a whole word, a value of a field a holder's collection declares as his
(`"his"` in its manifest, read through `rows.select`), naming file:line and the holder, never the value.

Varied: ES and EN; a name, and an address copied WITHOUT its label; `data.py` and an escaped seed file; installed
through the door with no task at all (the errand and CLI paths are the same call); the widget's own shipped
vocabulary (a groups collection that declares nothing of his: «family» in `font-family`); a value inside a longer word;
a scan cut by its budget.
"""
from __future__ import annotations

import json
import os

import pytest

from widgets import access, install
from widgets.check import data, sentinel

NAMES = {"es": ("Nora Ruiz", "Calle de la Feria 3"), "en": ("Ivy Chen", "12 Elm Street")}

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
def his(monkeypatch):
    """His contacts holder: names and addresses declared his, groups (the widget's own vocabulary) declared nothing."""
    store = {"contacts": [], "groups": [{"groupId": "g1", "name": "font family"}, {"groupId": "g2", "name": "Close Friends"}]}
    spec = {"contacts": {"id": "contactId", "label": "name", "his": ["name", "address", "phones.value"]},
            "groups": {"id": "groupId", "label": "name"}}
    monkeypatch.setattr(access, "holders", lambda: {"contactos"})
    monkeypatch.setattr("widgets.rows.declared", lambda wid: spec if wid == "contactos" else {})
    monkeypatch.setattr("widgets.rows.select", lambda wid, coll, where: [dict(r) for r in store.get(coll, [])])
    return store


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_an_address_copied_without_its_label_is_refused_at_the_door(tmp_path, his, lang):
    name, address = NAMES[lang]
    his["contacts"].append({"contactId": "c1", "name": name, "address": address, "phones": [{"value": "+34 600 111 222"}]})
    said, cut = install.copied(_widget(tmp_path, _COPY % f"casa: {address}", ["contacts.read"]))
    assert said.startswith("data.py:") and "contactos" in said and address not in said and not cut, said
    assert install.copied(_widget(tmp_path / "seed", _READS, ["contacts.read"], seed={"p": [{"x": name}]}))[0].startswith(
        "seed.json"), "an escaped seed still carries his value"
    assert install.copied(_widget(tmp_path / "clean", _READS, ["contacts.read"])) == ("", False)


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_every_install_is_held_to_it_whatever_row_asked(tmp_path, his, lang):
    """No task, no playbook: the door itself refuses (a generic errand and the CLI reach this same call)."""
    his["contacts"].append({"contactId": "c1", "name": NAMES[lang][0], "address": NAMES[lang][1]})
    res = install.install(_widget(tmp_path, _COPY % NAMES[lang][1], ["contacts.read"]))
    assert not res["ok"] and "contactos" in res["error"] and "nothing was installed" in res["error"]


def test_what_the_widget_ships_is_not_his(tmp_path, his):
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "status": "active"})
    css = "export function render(el){ el.style.cssText = 'font family: serif'; el.dataset.g = 'Close Friends'; }\n"
    folder = _widget(tmp_path, _READS, ["contacts.read"])
    with open(os.path.join(folder, "widget.js"), "w", encoding="utf-8") as fh:
        fh.write(css)
    assert install.copied(folder) == ("", False)


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_value_is_matched_as_a_whole_word_only(tmp_path, his, lang):
    name = NAMES[lang][0]
    his["contacts"].append({"contactId": "c1", "name": name})
    assert install.copied(_widget(tmp_path, _COPY % f"{name}x", []))[0] == ""
    assert install.copied(_widget(tmp_path / "w", _COPY % f"({name})", []))[0]


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_one_word_is_not_a_value_of_his_but_a_phone_or_email_is(tmp_path, his, lang):
    """Measured on a real base: 2,901 of 7,295 contact values were one word, and every shipped widget spelled some."""
    first = NAMES[lang][0].split()[0]
    his["contacts"].append({"contactId": "c1", "name": first, "phones": [{"value": "+34600111222"}]})
    assert install.copied(_widget(tmp_path, _COPY % first, []))[0] == ""
    assert install.copied(_widget(tmp_path / "p", _COPY % "+34600111222", []))[0].startswith("data.py:")


def test_a_scan_cut_by_its_budget_says_so(tmp_path, his):
    his["contacts"].extend({"contactId": f"c{n}", "name": f"Person {n:03d}"} for n in range(50))
    vals, cut = access.his_values(budget_s=-1)
    assert cut and not vals.get("contactos")


def test_the_check_hands_every_field_declared_his(his):
    row = sentinel.rows("contactos", "contacts")[0]
    assert row["address"].startswith(sentinel.MARK) and row["phones"][0]["value"].startswith(sentinel.MARK)
